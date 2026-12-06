"""Single-computer baseline (Part C): the same two jobs in plain Python, one process.

Uses exactly the same functions as the Spark jobs (logic.py), but a simple loop
and a Counter (a dictionary of counts) instead of map/reduceByKey across workers.
This gives (1) the "one computer" time for the speedup comparison and
(2) the reference output that `verify` compares the Spark output against.

  python3 jobs/serial.py --job topics   --input data/sample.jsonl --output results/topics_serial.tsv
  python3 jobs/serial.py --job coauthor --input data/sample.jsonl --output results/coauthor_serial.tsv
"""
import argparse
import os
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logic  # noqa: E402


def run_topics(input_path, topics_path):
    matcher = logic.build_matcher(logic.load_topics(topics_path))
    counts = Counter()
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            for key in logic.topic_keys(logic.parse_record(line), matcher):
                counts[key] += 1
    return counts


def run_coauthor(input_path, max_authors):
    counts = Counter()
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            for pair in logic.author_pairs(logic.parse_record(line), max_authors):
                counts[pair] += 1
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--job", choices=["topics", "coauthor"], required=True)
    ap.add_argument("--input", required=True, help="local JSON-lines file")
    ap.add_argument("--output", required=True)
    ap.add_argument("--topics", default="config/topics.json")
    ap.add_argument("--min-count", type=int, default=1)
    ap.add_argument("--max-authors", type=int, default=logic.MAX_AUTHORS)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    t0 = time.time()
    if args.job == "topics":
        counts = run_topics(args.input, args.topics)
        logic.write_topic_counts(counts.items(), args.output)
        info = "keys=%d" % len(counts)
    else:
        counts = run_coauthor(args.input, args.max_authors)
        rows = logic.write_pair_counts(counts.items(), args.output, args.min_count)
        info = "pairs=%d" % rows
    t1 = time.time()

    print("%s output=%s" % (info, args.output))
    print("JOB_TIME_SECONDS=%.2f" % (t1 - t0))


if __name__ == "__main__":
    main()
