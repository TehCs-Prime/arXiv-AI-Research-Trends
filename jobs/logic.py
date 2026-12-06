"""Shared job logic: plain Python functions, no Spark.

The Spark jobs (topics_spark.py, coauthor_spark.py) and the single-computer
baseline (serial.py) all call these SAME functions. So when `verify` finds
identical output, the only thing that differed was how the work was spread
across CPUs, which shows the parallel version is correct.

Input: one arXiv paper per line, as JSON (Kaggle "arxiv-metadata-oai-snapshot").
"""
import itertools
import json
import re
import unicodedata

# Papers whose category list contains any of these count as "AI papers".
AI_CATEGORIES = frozenset({"cs.AI", "cs.LG", "cs.CL", "cs.CV", "stat.ML"})

# Co-author job: skip papers with more authors than this. One paper with
# 1,000 authors alone would create ~500,000 pairs and drown out everything else.
MAX_AUTHORS = 30

# Special "topic" name used for the total number of AI papers per month
# (needed to turn counts into % share).
ALL_AI = "__all_ai__"

_MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
     "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}


# ---------------------------------------------------------------- parsing

def parse_record(line):
    """JSON line -> dict, or None if the line is empty or broken."""
    line = line.strip()
    if not line:
        return None
    try:
        rec = json.loads(line)
    except ValueError:
        return None
    return rec if isinstance(rec, dict) else None


def is_ai_paper(rec):
    """True if any of the paper's categories is an AI category."""
    cats = (rec.get("categories") or "").split()
    return any(c in AI_CATEGORIES for c in cats)


def first_month(rec):
    """Month of the FIRST version, as 'YYYY-MM' (e.g. 'Mon, 2 Apr 2007 ...' -> '2007-04').

    The first version date is when the paper first appeared; later versions
    are only revisions, and 'update_date' changes whenever metadata is edited.
    """
    versions = rec.get("versions") or []
    if not versions:
        return None
    parts = (versions[0].get("created") or "").split()
    # expected: ['Mon,', '2', 'Apr', '2007', '19:18:42', 'GMT']
    if len(parts) < 4 or parts[2] not in _MONTHS or not parts[3].isdigit():
        return None
    return "%s-%02d" % (parts[3], _MONTHS[parts[2]])


# ---------------------------------------------------------------- Job 1: topics

def _normalise_text(text):
    """lower-case, hyphens -> spaces, collapse all whitespace (abstracts contain newlines)."""
    return " ".join(text.lower().replace("-", " ").split())


def load_topics(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


def build_matcher(topics):
    """{topic: [phrases]} -> list of (topic, compiled regex), sorted by topic.

    Each phrase must appear as whole words; an optional plural 's'/'es' is allowed,
    e.g. 'transformer' matches 'Transformers' but not 'transformation'.
    """
    matcher = []
    for topic in sorted(topics):
        alts = sorted({re.escape(_normalise_text(p)) for p in topics[topic]})
        pattern = r"(?<![a-z0-9])(?:%s)(?:es|s)?(?![a-z0-9])" % "|".join(alts)
        matcher.append((topic, re.compile(pattern)))
    return matcher


def topics_of(rec, matcher):
    """Topics mentioned in title + abstract (each topic at most once)."""
    text = _normalise_text((rec.get("title") or "") + " " + (rec.get("abstract") or ""))
    return [topic for topic, rx in matcher if rx.search(text)]


def topic_keys(rec, matcher):
    """MAP step of Job 1: one paper -> list of (topic, month) keys.

    Always includes (ALL_AI, month) so we also get total AI papers per month.
    Non-AI papers or papers without a date produce nothing.
    """
    if rec is None or not is_ai_paper(rec):
        return []
    month = first_month(rec)
    if month is None:
        return []
    return [(ALL_AI, month)] + [(t, month) for t in topics_of(rec, matcher)]


# ---------------------------------------------------------------- Job 2: co-authors

_NON_NAME = re.compile(r"[^a-z' -]")


def clean_author(parts):
    """['Last', 'First', 'Suffix'] (arXiv 'authors_parsed') -> 'first last', or None.

    Accents removed and lower-case, so 'J. Müller' and 'J. Muller' become the same
    person; dots removed so 'E.L. Berger' == 'E. L. Berger'.
    """
    if not parts:
        return None
    last = parts[0] or ""
    first = parts[1] if len(parts) > 1 and parts[1] else ""
    name = unicodedata.normalize("NFKD", (first + " " + last).strip())
    name = "".join(ch for ch in name if not unicodedata.combining(ch)).lower()
    name = _NON_NAME.sub(" ", name.replace(".", " "))
    name = " ".join(name.split())
    return name or None


def author_names(rec):
    """Unique cleaned author names of one paper, sorted."""
    names = {clean_author(p) for p in (rec.get("authors_parsed") or [])}
    names.discard(None)
    return sorted(names)


def author_pairs(rec, max_authors=MAX_AUTHORS):
    """MAP step of Job 2: one AI paper -> every pair of its co-authors.

    Pairs are sorted (A < B) so (A, B) and (B, A) count as the same pair.
    Skips non-AI papers, single-author papers and papers with > max_authors authors.
    """
    if rec is None or not is_ai_paper(rec):
        return []
    names = author_names(rec)
    if len(names) < 2 or len(names) > max_authors:
        return []
    return list(itertools.combinations(names, 2))


# ---------------------------------------------------------------- Job 3: emerging terms

_MATH = re.compile(r"\$[^$]*\$")          # LaTeX formulas like $x^2$
_TOKEN = re.compile(r"[a-z][a-z0-9]+")     # words: start with a letter, >= 2 chars


def load_stopwords(path):
    with open(path, encoding="utf-8") as f:
        return frozenset(w.strip() for w in f if w.strip() and not w.startswith("#"))


def terms_of(rec, stopwords):
    """Set of 2- and 3-word terms in title + abstract (each counted once per paper).

    2-word term: both words are not stop words           e.g. 'diffusion model'
    3-word term: first and last word are not stop words  e.g. 'chain of thought'
    Plural 's' is NOT merged here (unlike Job 1): 'language models' and
    'language model' are separate terms; charts can merge them if needed.
    """
    text = (rec.get("title") or "") + " " + (rec.get("abstract") or "")
    text = _MATH.sub(" ", text.lower().replace("-", " "))
    words = _TOKEN.findall(text)
    keep = [w not in stopwords for w in words]
    terms = set()
    for i in range(len(words) - 1):
        if keep[i] and keep[i + 1]:
            terms.add(words[i] + " " + words[i + 1])
        if i + 2 < len(words) and keep[i] and keep[i + 2]:
            terms.add(words[i] + " " + words[i + 1] + " " + words[i + 2])
    return terms


def term_keys(rec, stopwords):
    """MAP step of Job 3: one paper -> list of (term, year) keys.

    Always includes (ALL_AI, year) so the share of papers using a term can be computed.
    """
    if rec is None or not is_ai_paper(rec):
        return []
    month = first_month(rec)
    if month is None:
        return []
    year = month[:4]
    return [(ALL_AI, year)] + [(t, year) for t in terms_of(rec, stopwords)]


# ---------------------------------------------------------------- output

def write_topic_counts(counts, path):
    """counts: iterable of ((topic, month), n) -> TSV sorted by topic, month. Returns rows."""
    rows = sorted(counts)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("topic\tmonth\tcount\n")
        for (topic, month), n in rows:
            f.write("%s\t%s\t%d\n" % (topic, month, n))
    return len(rows)


def write_term_counts(counts, path, min_count=1):
    """counts: iterable of ((term, year), n) -> TSV (NOT sorted). Returns rows written.

    Rows with n < min_count are dropped, except the ALL_AI totals (always kept).
    """
    rows = 0
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("term\tyear\tcount\n")
        for (term, year), n in counts:
            if n >= min_count or term == ALL_AI:
                f.write("%s\t%s\t%d\n" % (term, year, n))
                rows += 1
    return rows


def write_pair_counts(counts, path, min_count=1):
    """counts: iterable of ((a, b), n) -> TSV (NOT sorted: can be millions of rows).

    Only pairs with n >= min_count are written. Returns rows written.
    """
    rows = 0
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("author_a\tauthor_b\tcount\n")
        for (a, b), n in counts:
            if n >= min_count:
                f.write("%s\t%s\t%d\n" % (a, b, n))
                rows += 1
    return rows
