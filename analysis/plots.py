"""Part E: charts and tables from the job outputs and the benchmark.

Runs inside the Docker image (pandas, matplotlib, networkx), started by
`python run.py plots`. Reads results/<dataset>/*_spark.tsv (or *_serial.tsv) and
results/benchmark.csv; writes PNG charts + CSV/Markdown tables to results/charts/.

Chart rules (see docs/DEVLOG.md, Part E): light theme for the report, a fixed
4-colour categorical order checked for colour-blind safety, at most 4 lines per
chart with direct labels, one-hue sequential scale for the heatmap, small multiples
instead of many colours, a table next to every chart.
"""
import argparse
import os
import re
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALL_AI = "__all_ai__"
FIRST_YEAR, LAST_FULL_YEAR = 2012, 2025      # 2026 is partial (snapshot 2026-12-05)
PARTIAL_YEAR, PARTIAL_LABEL = 2026, "2026 (Jan to early Dec)"
MIN_JOINT = 3                                 # co-author charts: repeat collaborations only

# Colours (validated light-mode categorical order; see DEVLOG)
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
BLUE, BLUE_LIGHT, GRAY = "#257de0", "#9dc8f7", "#c2c2c2"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#ffffff", "#cce3fd", "#84b9f3", "#338ced",
                                                     "#2370cd", "#1757ac", "#0e3d7e"])

plt.rcParams.update({
    "figure.dpi": 150, "savefig.dpi": 150, "savefig.bbox": "tight",
    "font.family": "DejaVu Sans", "font.size": 9,
    "text.color": INK, "axes.labelcolor": INK2, "axes.edgecolor": AXIS,
    "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "grid.linestyle": "-",
    "xtick.color": INK2, "ytick.color": INK2, "lines.linewidth": 2,
    "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
    "legend.frameon": False, "axes.axisbelow": True,
    "figure.constrained_layout.use": True,
})


# --------------------------------------------------------------------------- helpers

def out_path(folder, name):
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


def save(fig, folder, name, note=None):
    if note:
        fig.text(0.01, -0.02, note, fontsize=7.5, color=INK2, ha="left", va="top")
    path = out_path(folder, name)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    print("  chart  " + os.path.relpath(path, ROOT))


def save_table(df, folder, name, floatfmt=".1f"):
    df.to_csv(out_path(folder, name + ".csv"), index=False)
    with open(out_path(folder, name + ".md"), "w", encoding="utf-8", newline="\n") as f:
        cols = list(df.columns)
        f.write("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n")
        for _, row in df.iterrows():
            cells = [format(v, floatfmt) if isinstance(v, float) else str(v) for v in row]
            f.write("| " + " | ".join(cells) + " |\n")
    print("  table  " + os.path.relpath(out_path(folder, name + ".csv"), ROOT) + " (+ .md)")


def read_output(dataset, job):
    for mode in ("spark", "serial"):
        p = os.path.join(ROOT, "results", dataset, "%s_%s.tsv" % (job, mode))
        if os.path.exists(p):
            return pd.read_csv(p, sep="\t", keep_default_na=False)
    return None


def end_labels(ax, series_by_name, colors, fmt="{:.1f}%"):
    """Direct labels at the right end of each line, nudged apart so they don't collide."""
    items = sorted(((s.iloc[-1], name) for name, s in series_by_name.items()), reverse=True)
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.055
    placed = []
    for y, name in items:
        yy = y
        for p in placed:
            if abs(yy - p) < gap:
                yy = p - gap
        placed.append(yy)
        x = series_by_name[name].index[-1]
        ax.annotate("%s  %s" % (name, fmt.format(y)), (x, y), xytext=(8, (yy - y) / (hi - lo) * 220),
                    textcoords="offset points", va="center", fontsize=8, color=INK,
                    arrowprops=None)
        ax.plot([x], [y], "o", ms=6, color=colors[name], mec="white", mew=1.5, zorder=5)


# --------------------------------------------------------------------------- Job 1: topics

def topic_charts(dataset, folder):
    t = read_output(dataset, "topics")
    if t is None:
        print("  (no topics output for %s - skipped)" % dataset)
        return
    t["year"] = t["month"].str[:4].astype(int)
    y = t.groupby(["topic", "year"])["count"].sum().unstack(fill_value=0)
    y = y.reindex(columns=range(FIRST_YEAR, PARTIAL_YEAR + 1), fill_value=0)   # small samples miss years
    total = y.loc[ALL_AI]
    topics = y.drop(ALL_AI)
    share = (topics.div(total.where(total > 0), axis=1) * 100).fillna(0)
    years = [c for c in share.columns if FIRST_YEAR <= c <= LAST_FULL_YEAR]
    sh = share[years]

    # 1) AI papers per year
    fig, ax = plt.subplots(figsize=(8, 3.6))
    yrs = [c for c in total.index if FIRST_YEAR <= c <= PARTIAL_YEAR]
    ax.bar([str(c) for c in yrs], [total[c] for c in yrs], width=0.6,
           color=[BLUE_LIGHT if c == PARTIAL_YEAR else BLUE for c in yrs])
    for c in (yrs[0], LAST_FULL_YEAR, PARTIAL_YEAR):
        if c in yrs:
            ax.annotate("{:,}".format(int(total[c])), (str(c), total[c]), xytext=(0, 3),
                        textcoords="offset points", ha="center", fontsize=8)
    ax.set_title("AI papers per year (first-version date)")
    ax.set_ylabel("papers")
    ax.grid(axis="x", visible=False)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: "{:,.0f}".format(v)))
    save(fig, folder, "topics_ai_papers_per_year.png",
         "AI = categories cs.AI, cs.LG, cs.CL, cs.CV, stat.ML. Light bar: %s, partial year." % PARTIAL_LABEL)

    # 2) heatmap: rows ordered by peak year -> reads like a history of AI
    peak = sh.idxmax(axis=1)
    order = sh.assign(_p=peak, _m=sh.max(axis=1)).sort_values(["_p", "_m"], ascending=[True, False]).index
    hm = sh.loc[order]
    fig, ax = plt.subplots(figsize=(9, 0.3 * len(hm) + 1.4))
    im = ax.imshow(hm.values, aspect="auto", cmap=SEQ, vmin=0)
    ax.set_xticks(range(len(years)), [str(c) for c in years])
    ax.set_yticks(range(len(hm)), hm.index)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
    cb.set_label("% of AI papers that year", color=INK2)
    cb.outline.set_visible(False)
    ax.set_title("Share of AI papers mentioning each topic (rows ordered by peak year)")
    save(fig, folder, "topics_heatmap.png", "Darker = larger share. Exact values: topics_trend_table.csv.")

    # 3) rising and falling (max 4 lines each, direct labels)
    change = sh[LAST_FULL_YEAR] - sh[2020]
    rising = change.sort_values(ascending=False).index[:4]
    drop = sh.max(axis=1) - sh[LAST_FULL_YEAR]
    falling = drop[peak < 2020].sort_values(ascending=False).index[:4]
    for name, group, title in [("topics_rising.png", rising, "Rising topics: share of AI papers"),
                               ("topics_falling.png", falling, "Falling topics: share of AI papers (peaked before 2020)")]:
        fig, ax = plt.subplots(figsize=(8, 4))
        colors = {}
        for i, topic in enumerate(group):
            colors[topic] = SERIES[i]
            ax.plot(years, sh.loc[topic], color=SERIES[i], label=topic)
        ax.set_xlim(years[0], years[-1] + 0.3)
        ax.set_ylim(0, sh.loc[group].values.max() * 1.12)
        end_labels(ax, {tp: sh.loc[tp] for tp in group}, colors)
        ax.set_title(title)
        ax.set_ylabel("% of AI papers")
        ax.legend(loc="upper left", fontsize=8)
        ax.set_xticks(years[::2])
        save(fig, folder, name, "Years %d-%d (full years). Exact values: topics_trend_table.csv."
             % (years[0], years[-1]))

    # 4) small multiples: every topic, one line each
    ordered = sh[LAST_FULL_YEAR].sort_values(ascending=False).index
    cols = 6
    rows = -(-len(ordered) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(13, 2.3 * rows), sharex=True)
    for ax, topic in zip(axes.flat, ordered):
        s = sh.loc[topic]
        ax.plot(years, s, color=BLUE, lw=1.6)
        ax.fill_between(years, s, color=BLUE, alpha=0.10, lw=0)
        ax.plot([years[-1]], [s.iloc[-1]], "o", ms=4, color=BLUE)
        ax.set_title(textwrap.fill(topic, 26), fontsize=8.5, fontweight="bold")
        ax.set_ylim(0, max(s.max() * 1.25, 0.5))
        ax.annotate("%.1f%%" % s.iloc[-1], (years[-1], s.iloc[-1]), xytext=(-2, 6),
                    textcoords="offset points", ha="right", fontsize=7.5)
        ax.tick_params(labelsize=7)
        ax.set_xticks([years[0], 2018, years[-1]])
    for ax in list(axes.flat)[len(ordered):]:
        ax.set_visible(False)
    fig.suptitle("Every topic: %% of AI papers per year, %d-%d (each panel has its own scale)"
                 % (years[0], years[-1]), x=0.01, ha="left", fontweight="bold", fontsize=11)
    save(fig, folder, "topics_small_multiples.png", "Sorted by share in %d." % LAST_FULL_YEAR)

    # 5) table
    tab = pd.DataFrame({
        "topic": sh.index,
        "papers_total": topics.sum(axis=1).reindex(sh.index).astype(int),
        "share_2015_%": sh.get(2015), "share_2020_%": sh[2020], "share_%d_%%" % LAST_FULL_YEAR: sh[LAST_FULL_YEAR],
        "change_2020_%d_pts" % LAST_FULL_YEAR: change, "peak_year": peak.astype(int),
        "share_%s_%%" % PARTIAL_YEAR: share.get(PARTIAL_YEAR, pd.Series(dtype=float)).reindex(sh.index),
    })
    tab["trend"] = ["rising" if c >= 1 else "falling" if c <= -1 else "stable" for c in tab.iloc[:, 5]]
    save_table(tab.sort_values(tab.columns[5], ascending=False), folder, "topics_trend_table")


# --------------------------------------------------------------------------- Job 2: co-authors

def hbar(ax, labels, values, color=BLUE):
    pos = range(len(labels))[::-1]
    ax.barh(list(pos), values, height=0.6, color=color)
    ax.set_yticks(list(pos), labels, fontsize=8)
    ax.grid(axis="y", visible=False)
    for p, v in zip(pos, values):
        ax.annotate("{:,}".format(int(v)), (v, p), xytext=(3, 0), textcoords="offset points",
                    va="center", fontsize=7.5)
    ax.set_xlim(0, max(values) * 1.12)


def coauthor_charts(dataset, folder):
    c = read_output(dataset, "coauthor")
    if c is None:
        print("  (no coauthor output for %s - skipped)" % dataset)
        return
    strong = c[c["count"] >= MIN_JOINT]
    note = ("Repeat collaborations only (>= %d joint AI papers): arXiv has no author IDs, so common names "
            "merge different people;\nrequiring repeated joint papers removes most false links." % MIN_JOINT)

    top = c.nlargest(20, "count")
    fig, ax = plt.subplots(figsize=(8, 5.6))
    hbar(ax, [("%s & %s" % (a, b)).title() for a, b in zip(top.author_a, top.author_b)], top["count"].tolist())
    ax.set_title("Top 20 co-author pairs (joint AI papers)")
    ax.set_xlabel("joint papers")
    save(fig, folder, "coauthor_top_pairs.png", "Names are as written on arXiv, lower-cased and accents removed.")
    save_table(top.rename(columns={"count": "joint_papers"}), folder, "coauthor_top_pairs")

    G = nx.Graph()
    G.add_weighted_edges_from(strong[["author_a", "author_b", "count"]].itertuples(index=False))
    if G.number_of_nodes() == 0:
        print("  (no pairs with >= %d joint papers - sample too small for the network charts)" % MIN_JOINT)
        return
    deg = pd.Series(dict(G.degree())).sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(8, 5.6))
    hbar(ax, [n.title() for n in deg.index[:20]], deg.values[:20].tolist())
    ax.set_title("Most connected authors: number of repeat co-authors")
    ax.set_xlabel("distinct co-authors with >= %d joint papers" % MIN_JOINT)
    save(fig, folder, "coauthor_most_connected.png", note)

    # ties are broken by name so every run gives the same order (sets have no fixed order)
    comms = sorted(nx.community.louvain_communities(G, weight="weight", seed=42), key=lambda c: (-len(c), min(c)))
    for i, cm in enumerate(comms):
        for n in cm:
            G.nodes[n]["community"] = i + 1
    for n, d in G.degree():
        G.nodes[n]["degree"] = d
    nx.write_gexf(G, out_path(folder, "coauthor_graph.gexf"))
    print("  graph  " + os.path.relpath(out_path(folder, "coauthor_graph.gexf"), ROOT) + " (open in Gephi)")

    rows = []
    for i, cm in enumerate(comms[:15]):
        sub = G.subgraph(cm)
        topn = sorted(cm, key=lambda n: (-sub.degree(n), n))[:5]
        rows.append({"community": i + 1, "authors": len(cm),
                     "joint_papers": int(sum(d["weight"] for _, _, d in sub.edges(data=True))),
                     "most_connected_members": ", ".join(n.title() for n in topn)})
    save_table(pd.DataFrame(rows), folder, "coauthor_communities")

    k = min(6, len(comms))
    fig, axes = plt.subplots(2, 3, figsize=(13, 8.5))
    for ax, i in zip(axes.flat, range(k)):
        cm = comms[i]
        sub = G.subgraph(cm)
        keep = sorted(cm, key=lambda n: (-sub.degree(n), n))[:45]
        sub = G.subgraph(keep)
        pos = nx.spring_layout(sub, seed=42, weight="weight", k=0.6)
        w = [0.4 + 0.25 * d["weight"] for _, _, d in sub.edges(data=True)]
        nx.draw_networkx_edges(sub, pos, ax=ax, width=w, edge_color=GRAY, alpha=0.7)
        sizes = [20 + 18 * sub.degree(n) for n in sub]
        nx.draw_networkx_nodes(sub, pos, ax=ax, node_size=sizes, node_color=BLUE, edgecolors="white", linewidths=1)
        hubs = []
        for n in sorted(sub, key=lambda n: -sub.degree(n)):
            if len(hubs) == 4:
                break
            if all(abs(pos[n][0] - pos[h][0]) > 0.35 or abs(pos[n][1] - pos[h][1]) > 0.12 for h in hubs):
                hubs.append(n)
        for n in hubs:
            ax.annotate(n.title(), pos[n], xytext=(0, 7), textcoords="offset points", ha="center",
                        fontsize=7.5, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
        ax.set_title("Group %d: %d authors%s" % (i + 1, len(cm), " (45 most connected shown)" if len(cm) > 45 else ""),
                     fontsize=9)
        ax.axis("off")
    for ax in list(axes.flat)[k:]:
        ax.set_visible(False)
    fig.suptitle("Research groups: the 6 largest co-author communities (Louvain)", x=0.01, ha="left",
                 fontweight="bold", fontsize=11)
    save(fig, folder, "coauthor_communities.png",
         note + " Node size = number of repeat co-authors; line width = joint papers.\n"
         "Full network with communities: coauthor_graph.gexf (Gephi). Members: coauthor_communities.csv.")
    print("  network: %d authors, %d repeat-collaboration links, %d communities"
          % (G.number_of_nodes(), G.number_of_edges(), len(comms)))


# --------------------------------------------------------------------------- Job 3: terms

URL_WORDS = {"https", "http", "www", "github", "com", "org", "io", "available", "code", "html", "et", "al"}


def _ends_in_acronym(t):
    """'language models llms', 'networks cnns': the last word abbreviates the phrase, so the term
    is a fragment of 'large language models (llms)'. Detected when the last word (minus plural s)
    ends with the initials of the words before it."""
    words = t.split()
    last = words[-1][:-1] if words[-1].endswith("s") else words[-1]
    initials = "".join(w[0] for w in words[:-1])
    return 2 <= len(last) <= 5 and last.endswith(initials)


def _key(t):
    """Singular/plural-blind form: 'neural networks' and 'neural network' compare equal."""
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in t.split())


def _inside(a, b):
    """True if the words of a appear contiguously inside b (ignoring plural s)."""
    return (" " + _key(a) + " ") in (" " + _key(b) + " ")


def _chained(a, b):
    """True if a's last words are b's first words (or the reverse): 'large language' / 'language models'."""
    wa, wb = _key(a).split(), _key(b).split()
    for k in range(1, min(len(wa), len(wb))):
        if wa[-k:] == wb[:k] or wb[-k:] == wa[:k]:
            return True
    return False


def pick_distinct(ranked, n, share, pool):
    """Ranked terms -> n distinct phrases for a chart.

    A 2-/3-word term is often a fragment of a longer phrase ('language models', 'large language',
    'models llms' all come from 'large language models (llms)'). So: replace a term by the longest
    term in `pool` that contains it and is used almost as often (>= 70%); then drop terms already
    covered by, or chained onto, a picked phrase with a similar share (0.5x-2x). URL pieces are skipped.
    """
    picked = []
    for t in ranked:
        if URL_WORDS & set(t.split()) or _ends_in_acronym(t):
            continue
        longer = [u for u in pool if len(u) > len(t) and _inside(t, u) and share[u] >= 0.7 * share[t]
                  and not URL_WORDS & set(u.split()) and not _ends_in_acronym(u)]
        if longer:
            t = max(longer, key=lambda u: share[u])
        if any(_inside(t, p) or _inside(p, t) for p in picked):
            continue
        if any(_chained(t, p) and 0.5 <= share[t] / max(share[p], 1e-9) <= 2 for p in picked):
            continue
        picked.append(t)
        if len(picked) == n:
            break
    return picked


def dumbbell(ax, labels, before, after, y0, y1):
    pos = list(range(len(labels)))[::-1]
    for p, b, a in zip(pos, before, after):
        ax.plot([b, a], [p, p], color=GRAY, lw=2, zorder=1)
    ax.scatter(before, pos, s=40, color=BLUE_LIGHT, edgecolors="white", linewidths=1.5, zorder=2, label=str(y0))
    ax.scatter(after, pos, s=40, color="#1757ac", edgecolors="white", linewidths=1.5, zorder=3, label=str(y1))
    for p, a in zip(pos, after):
        ax.annotate("%.1f%%" % a, (a, p), xytext=(6, 0), textcoords="offset points", va="center", fontsize=7.5)
    ax.set_yticks(pos, labels, fontsize=8)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("% of AI papers using the term")
    ax.legend(loc="lower right", ncol=2, fontsize=8)


def term_charts(dataset, folder):
    t = read_output(dataset, "terms")
    if t is None:
        print("  (no terms output for %s - skipped)" % dataset)
        return
    t["year"] = t["year"].astype(int)
    tot = t[t.term == ALL_AI].set_index("year")["count"]
    p = t[t.term != ALL_AI].pivot_table(index="term", columns="year", values="count", fill_value=0)
    share = p.div(tot, axis=1) * 100
    min_papers = max(3, int(tot.get(LAST_FULL_YEAR, 0) * 0.002))  # >= 0.2% of the year's papers

    for name, y0, y1, ok, asc, title in [
        ("terms_rising.png", 2021, LAST_FULL_YEAR, p.get(LAST_FULL_YEAR, 0) >= min_papers, False,
         "Fastest rising terms, %d to %d (data-driven, no keyword list)"),
        ("terms_falling.png", 2018, LAST_FULL_YEAR, p.get(2018, 0) >= min_papers, True,
         "Fastest falling terms, %d to %d")]:
        if y0 not in share.columns or y1 not in share.columns:
            continue
        full_diff = share[y1] - share[y0]
        diff = full_diff[ok].sort_values(ascending=asc)
        col = y1 if not asc else y0          # the year the term is common in
        pool = list(share.index[(p[col] >= min_papers).values])
        terms = pick_distinct(diff.index[:300], 15, share[col], pool)
        terms = sorted(terms, key=lambda x: full_diff[x], reverse=not asc)
        fig, ax = plt.subplots(figsize=(8, 5.4))
        dumbbell(ax, terms, share.loc[terms, y0], share.loc[terms, y1], y0, y1)
        ax.set_title(title % (y0, y1))
        save(fig, folder, name, "2- and 3-word terms in titles + abstracts; overlapping terms and URL pieces removed.")
        save_table(pd.DataFrame({"term": terms, "share_%d_%%" % y0: share.loc[terms, y0].values,
                                 "share_%d_%%" % y1: share.loc[terms, y1].values,
                                 "papers_%d" % y1: p.loc[terms, y1].astype(int).values}),
                   folder, name[:-4])

    early = [y for y in (2018, 2019, 2020, 2021) if y in p.columns]
    if early and LAST_FULL_YEAR in p.columns:
        new = p[(p[early].sum(axis=1) <= 2) & (p[LAST_FULL_YEAR] >= min_papers)]
        new_terms = pick_distinct(new.sort_values(LAST_FULL_YEAR, ascending=False).index, 25,
                                  share[LAST_FULL_YEAR], list(new.index))
        save_table(pd.DataFrame({"term": new_terms, "papers_2018_2021": new.loc[new_terms, early].sum(axis=1).astype(int).values,
                                 "papers_%d" % LAST_FULL_YEAR: new.loc[new_terms, LAST_FULL_YEAR].astype(int).values}),
                   folder, "terms_brand_new")

    if "github com" in share.index:
        years = [y for y in share.columns if FIRST_YEAR <= y <= LAST_FULL_YEAR]
        s = share.loc["github com", years]
        fig, ax = plt.subplots(figsize=(8, 3.4))
        ax.plot(years, s, color=BLUE)
        ax.fill_between(years, s, color=BLUE, alpha=0.10, lw=0)
        ax.plot([years[-1]], [s.iloc[-1]], "o", ms=6, color=BLUE, mec="white", mew=1.5)
        ax.annotate("%.1f%%" % s.iloc[-1], (years[-1], s.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=8)
        ax.set_title("Side finding: AI papers linking to code on GitHub")
        ax.set_ylabel("% of AI papers")
        ax.set_xticks(years[::2])
        save(fig, folder, "terms_github_links.png", "Abstracts containing 'github.com'.")


# --------------------------------------------------------------------------- benchmark

def bench_charts(csv_paths, folder):
    """csv_paths: one or more benchmark CSVs (e.g. one per teammate); rows are combined."""
    found = [p for p in csv_paths if os.path.exists(p)]
    for p in csv_paths:
        if p not in found:
            print("  (no %s - run `python run.py bench` first)" % os.path.relpath(p, ROOT))
    if not found:
        return
    b = pd.concat([pd.read_csv(p) for p in found], ignore_index=True)
    if len(found) > 1:
        print("  combined %d CSV files, setups: %s" % (len(found), ", ".join(sorted(b.label.astype(str).unique()))))
    med = (b.groupby(["label", "dataset", "dataset_mb", "mode", "job", "workers", "total_cores"])["job_seconds"]
             .agg(["median", "min", "max", "count"]).reset_index())
    summary = []
    for (label, dataset), g in med.groupby(["label", "dataset"]):
        sub = os.path.join(folder, re.sub(r"[^A-Za-z0-9_.-]", "_", "%s_%s" % (label, dataset)))
        spark = g[g["mode"] == "spark"]
        serial = g[g["mode"] == "serial"].set_index("job")["median"]
        jobs = [j for j in ["topics", "coauthor", "terms"] if j in set(spark.job)]
        if not jobs:
            continue
        colors = {j: SERIES[i] for i, j in enumerate(["topics", "coauthor", "terms"])}
        workers = sorted(spark.workers.unique())
        size = "%.0f MB" % g.dataset_mb.iloc[0]
        rep = int(g["count"].max())

        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        for j in jobs:
            s = spark[spark.job == j].set_index("workers").sort_index()
            ax.errorbar(s.index, s["median"], yerr=[s["median"] - s["min"], s["max"] - s["median"]],
                        color=colors[j], marker="o", ms=6, mec="white", mew=1.5, capsize=3, label="%s (Spark)" % j)
            if j in serial:
                ax.axhline(serial[j], color=colors[j], lw=1, ls=(0, (4, 3)))
                ax.annotate("%s serial (1 core) %.1f s" % (j, serial[j]), (workers[0], serial[j]),
                            xytext=(0, 4), textcoords="offset points", fontsize=7.5, color=INK2, ha="left")
        ax.set_xticks(workers)
        ax.set_xlabel("Spark workers (%d cores each)" % (spark.total_cores.iloc[0] // spark.workers.iloc[0]))
        ax.set_ylabel("job time (s)")
        top = max([spark[spark.job.isin(jobs)]["max"].max()] + [serial[j] for j in jobs if j in serial])
        ax.set_ylim(0, top * 1.15)
        ax.set_title("Run time vs workers - %s, %s (%s)" % (dataset, size, label))
        ax.legend(fontsize=8)
        save(fig, sub, "bench_runtime.png", "Median of %d repeat(s); bars show min-max. Dashed: serial baseline." % rep)

        scaling = len(workers) > 1 and workers[0] == 1  # speedup/efficiency need a 1-worker run to compare with
        if not scaling:
            print("  (%s: only %s worker(s) - no speedup/efficiency charts)" % (dataset, ", ".join(map(str, workers))))
        if scaling:
            fig, ax = plt.subplots(figsize=(7.5, 4.2))
            ax.plot(workers, workers, color=GRAY, lw=1.5, ls=(0, (4, 3)), label="ideal (linear)")
            for j in jobs:
                s = spark[spark.job == j].set_index("workers").sort_index()["median"]
                if workers[0] in s:
                    sp = s.loc[workers[0]] / s * workers[0]
                    ax.plot(sp.index, sp.values, color=colors[j], marker="o", ms=6, mec="white", mew=1.5, label=j)
            ax.set_xticks(workers)
            ax.set_xlabel("Spark workers")
            ax.set_ylabel("speedup vs %d worker" % workers[0])
            ax.set_ylim(0, max(workers) * 1.1)
            ax.set_title("Speedup (scalability) - %s (%s)" % (dataset, label))
            ax.legend(fontsize=8)
            save(fig, sub, "bench_speedup.png", "Speedup(N) = T(%d worker) / T(N workers). Ideal = N." % workers[0])

            fig, ax = plt.subplots(figsize=(7.5, 4.2))
            ax.axhline(1, color=GRAY, lw=1.5, ls=(0, (4, 3)), label="ideal (100%)")
            for j in jobs:
                s = spark[spark.job == j].set_index("workers").sort_index()["median"]
                if workers[0] in s:
                    eff = (s.loc[workers[0]] / s * workers[0]) / pd.Series(s.index, index=s.index)
                    ax.plot(eff.index, eff.values, color=colors[j], marker="o", ms=6, mec="white", mew=1.5, label=j)
            ax.set_xticks(workers)
            ax.set_xlabel("Spark workers")
            ax.set_ylabel("parallel efficiency")
            ax.set_ylim(0, 1.2)
            ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
            ax.set_title("Parallel efficiency - %s (%s)" % (dataset, label))
            ax.legend(fontsize=8)
            save(fig, sub, "bench_efficiency.png", "Efficiency(N) = Speedup(N) / N.")

        for j in jobs:
            s = spark[spark.job == j].set_index("workers").sort_index()
            for n, row in s.iterrows():
                summary.append({"label": label, "dataset": dataset, "job": j, "workers": n,
                                "cores": int(row.total_cores), "median_s": row["median"],
                                "serial_s": serial.get(j, float("nan")),
                                "speedup_vs_serial": serial.get(j, float("nan")) / row["median"],
                                "speedup_vs_1worker": (s["median"].loc[1] / row["median"]) if 1 in s.index else float("nan"),
                                "repeats": int(row["count"])})
    if summary:
        save_table(pd.DataFrame(summary), folder, "bench_summary", floatfmt=".2f")

    # data-size scaling (if several dataset sizes were benchmarked)
    for label, g in med.groupby("label"):
        if g.dataset.nunique() < 2:
            continue
        top_w = g[g["mode"] == "spark"].workers.max()
        fig, axes = plt.subplots(1, 3, figsize=(13, 3.8), sharey=False)
        for ax, j in zip(axes, ["topics", "coauthor", "terms"]):
            for mode, w, col, lab in [("serial", 0, SERIES[1], "serial (1 core)"),
                                      ("spark", top_w, SERIES[0], "Spark, %d workers" % top_w)]:
                s = g[(g["mode"] == mode) & (g.job == j) & (g.workers == w)].sort_values("dataset_mb")
                if len(s):
                    ax.plot(s.dataset_mb, s["median"], color=col, marker="o", ms=6, mec="white", mew=1.5, label=lab)
            ax.set_title(j, fontsize=10)
            ax.set_xlabel("dataset size (MB)")
            ax.set_ylabel("job time (s)")
            ax.legend(fontsize=8)
        fig.suptitle("Run time vs data size (%s)" % label, x=0.01, ha="left", fontweight="bold", fontsize=11)
        save(fig, os.path.join(folder, re.sub(r"[^A-Za-z0-9_.-]", "_", label)), "bench_datasize.png",
             "Where the lines cross, Spark starts to beat one computer.")

    # setups side by side (e.g. one laptop vs several cloud VMs): scaling from 1 worker, per job
    for dataset, g in med[med["mode"] == "spark"].groupby("dataset"):
        labels = sorted(l for l, s in g.groupby("label") if 1 in set(s.workers) and s.workers.nunique() > 1)
        if len(labels) < 2:
            continue
        colors = {l: SERIES[i % len(SERIES)] for i, l in enumerate(labels)}
        top = int(g[g.label.isin(labels)].workers.max())
        fig, axes = plt.subplots(1, 3, figsize=(13, 3.9), sharey=True)
        for ax, j in zip(axes, ["topics", "coauthor", "terms"]):
            ax.plot([1, top], [1, top], color=GRAY, lw=1.5, ls=(0, (4, 3)), label="ideal (linear)")
            for l in labels:
                s = g[(g.label == l) & (g.job == j)].set_index("workers").sort_index()["median"]
                if 1 not in s.index:
                    continue
                sp = s.loc[1] / s
                ax.plot(sp.index, sp.values, color=colors[l], marker="o", ms=6, mec="white", mew=1.5, label=l)
                for n, v in sp.items():
                    if n > 1:  # last point: label to the right; middle points: below, clear of the line
                        last = n == sp.index[-1]
                        ax.annotate("%.2fx" % v, (n, v), xytext=(6, -3) if last else (2, -14),
                                    textcoords="offset points", fontsize=8, color=INK2)
            ax.set_title(j, fontsize=10)
            ax.set_xticks(range(1, top + 1))
            ax.set_xlim(0.8, top + 0.5)
            ax.set_ylim(0, top * 1.1)
            ax.set_xlabel("Spark workers")
        axes[0].set_ylabel("speedup vs 1 worker")
        axes[0].legend(fontsize=8, loc="upper left")
        fig.suptitle("Scaling: same jobs, different setups - %s" % dataset, x=0.01, ha="left",
                     fontweight="bold", fontsize=11)
        save(fig, os.path.join(folder, "compare"), "bench_compare_scaling_%s.png" % dataset,
             "Speedup(N) = T(1 worker) / T(N workers) within each setup. Ideal = N.")


# --------------------------------------------------------------------------- main

def guarded(make, *args):
    """One chart group failing (e.g. a tiny sample with missing years) must not stop the others."""
    try:
        make(*args)
    except Exception as e:  # noqa: BLE001
        print("  WARNING: %s skipped (%s: %s)" % (make.__name__, type(e).__name__, e))


def main():
    ap = argparse.ArgumentParser(description="Make the charts (Part E).")
    ap.add_argument("--dataset", default=None, help="dataset whose job outputs to chart (default: largest in results/)")
    ap.add_argument("--bench", nargs="+", default=[os.path.join(ROOT, "results", "benchmark.csv")],
                    help="one or more benchmark CSVs (rows are combined)")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "charts"))
    a = ap.parse_args()

    ds = a.dataset
    if ds is None:
        cands = [d for d in os.listdir(os.path.join(ROOT, "results"))
                 if os.path.exists(os.path.join(ROOT, "results", d, "topics_spark.tsv"))
                 or os.path.exists(os.path.join(ROOT, "results", d, "topics_serial.tsv"))]
        ds = max(cands, key=lambda d: sum(os.path.getsize(os.path.join(ROOT, "results", d, f))
                                          for f in os.listdir(os.path.join(ROOT, "results", d)))) if cands else None
    if ds:
        folder = os.path.join(a.out, ds)
        print("Results charts for dataset '%s' -> %s" % (ds, os.path.relpath(folder, ROOT)))
        for make in (topic_charts, coauthor_charts, term_charts):
            guarded(make, ds, folder)
    else:
        print("No job outputs in results/ yet (run `python run.py verify --dataset NAME` or `job`).")
    print("Benchmark charts -> %s" % os.path.relpath(os.path.join(a.out, "benchmark"), ROOT))
    guarded(bench_charts, [os.path.join(ROOT, p) if not os.path.isabs(p) else p for p in a.bench],
                 os.path.join(a.out, "benchmark"))


if __name__ == "__main__":
    main()
