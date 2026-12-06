"""Single-computer baseline (Part C): the same three jobs in plain Python, one process.

Uses exactly the same functions as the Spark jobs (logic.py), but a simple loop
and a Counter (a dictionary of counts) instead of map/reduceByKey across workers.
This gives (1) the "one computer" time for the speedup comparison and
(2) the reference output that `verify` compares the Spark output against.

Big inputs and RAM: Job 3 (terms) on the full dataset has tens of millions of
distinct keys, too many for one dictionary on a laptop (10% sample: 5.8 M keys,
1.2 GB). So, like any single computer with data bigger than its memory, the
serial version can split the work into K "buckets" on disk:
  pass 1: read the input once, write every key to bucket hash(key) % K
  pass 2: count one bucket at a time (each fits in memory) and write the result
The output is identical; only the memory use changes. K is chosen from the
input size unless --buckets is given.

  python3 jobs/serial.py --job topics   --input data/sample.jsonl --output results/topics_serial.tsv
  python3 jobs/serial.py --job coauthor --input data/sample.jsonl --output results/coauthor_serial.tsv
  python3 jobs/serial.py --job terms    --input data/sample.jsonl --output results/terms_serial.tsv
"""
import argparse
import math
import os
import shutil
import sys
import tempfile
import time
import zlib
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logic  # noqa: E402

# Input bytes per bucket for the automatic choice (measured on the 10% sample:
# 577 MB of input -> 132 MB peak for coauthor, 1.2 GB peak for terms).
AUTO_BYTES_PER_BUCKET = {"topics": None, "coauthor": 2_000_000_000, "terms": 300_000_000}


def key_function(job, args):
    """The MAP step of each job: paper -> list of keys (from logic.py)."""
    if job == "topics":
        matcher = logic.build_matcher(logic.load_topics(args.topics))
        return lambda rec: logic.topic_keys(rec, matcher)
    if job == "coauthor":
        return lambda rec: logic.author_pairs(rec, args.max_authors)
    stopwords = logic.load_stopwords(args.stopwords)
    return lambda rec: logic.term_keys(rec, stopwords)


def count_in_memory(input_path, keys_of):
    counts = Counter()
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            for key in keys_of(logic.parse_record(line)):
                counts[key] += 1
    return counts


def count_with_buckets(input_path, keys_of, buckets, tmp_root=None):
    """Yields ((k1, k2), n) for all keys, using `buckets` files on disk."""
    tmp = tempfile.mkdtemp(prefix="serial-buckets-", dir=tmp_root)
    try:
        files = [open(os.path.join(tmp, "b%03d" % i), "w", encoding="utf-8", newline="\n")
                 for i in range(buckets)]
        with open(input_path, encoding="utf-8") as f:            # pass 1
            for line in f:
                for k1, k2 in keys_of(logic.parse_record(line)):
                    files[zlib.crc32(k1.encode("utf-8")) % buckets].write(k1 + "\t" + k2 + "\n")
        for fh in files:
            fh.close()
        for i in range(buckets):                                   # pass 2
            counts = Counter()
            with open(os.path.join(tmp, "b%03d" % i), encoding="utf-8") as fh:
                for line in fh:
                    counts[tuple(line.rstrip("\n").split("\t"))] += 1
            yield from counts.items()
            del counts
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def choose_buckets(job, input_path, requested):
    if requested is not None:
        return max(1, requested)
    per = AUTO_BYTES_PER_BUCKET[job]
    if per is None:
        return 1
    return max(1, math.ceil(os.path.getsize(input_path) / per))


# Kept for the unit tests and for reading clarity.
def run_topics(input_path, topics_path):
    matcher = logic.build_matcher(logic.load_topics(topics_path))
    return count_in_memory(input_path, lambda rec: logic.topic_keys(rec, matcher))


def run_coauthor(input_path, max_authors):
    return count_in_memory(input_path, lambda rec: logic.author_pairs(rec, max_authors))


def run_terms(input_path, stopwords_path):
    stopwords = logic.load_stopwords(stopwords_path)
    return count_in_memory(input_path, lambda rec: logic.term_keys(rec, stopwords))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--job", choices=["topics", "coauthor", "terms"], required=True)
    ap.add_argument("--input", required=True, help="local JSON-lines file")
    ap.add_argument("--output", required=True)
    ap.add_argument("--topics", default="config/topics.json")
    ap.add_argument("--stopwords", default="config/stopwords.txt")
    ap.add_argument("--min-count", type=int, default=None,
                    help="default: 1 for coauthor, 3 for terms (same as the Spark jobs)")
    ap.add_argument("--max-authors", type=int, default=logic.MAX_AUTHORS)
    ap.add_argument("--buckets", type=int, default=None,
                    help="split counting into this many on-disk buckets (default: from input size)")
    ap.add_argument("--tmp-dir", default=None, help="where bucket files go (default: system temp)")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    buckets = choose_buckets(args.job, args.input, args.buckets)
    keys_of = key_function(args.job, args)

    t0 = time.time()
    if buckets == 1:
        counts = count_in_memory(args.input, keys_of).items()
    else:
        counts = count_with_buckets(args.input, keys_of, buckets, args.tmp_dir)

    if args.job == "topics":
        info = "keys=%d" % logic.write_topic_counts(counts, args.output)
    elif args.job == "coauthor":
        rows = logic.write_pair_counts(counts, args.output,
                                       1 if args.min_count is None else args.min_count)
        info = "pairs=%d" % rows
    else:
        rows = logic.write_term_counts(counts, args.output,
                                       3 if args.min_count is None else args.min_count)
        info = "rows=%d" % rows
    t1 = time.time()

    print("%s buckets=%d output=%s" % (info, buckets, args.output))
    print("JOB_TIME_SECONDS=%.2f" % (t1 - t0))


if __name__ == "__main__":
    main()
