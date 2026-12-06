"""Job 3 on Spark: emerging terms. How many AI papers use each 2-/3-word term, per year.

A large-scale WordCount (the classic MapReduce example), data-driven: unlike
Job 1 it does not depend on our hand-made topic list.
  textFile   : each worker reads its own blocks of the input file from HDFS
  map        : line -> paper (dict)
  flatMap    : paper -> [(term, year), ...]    (logic.term_keys, each term once per paper)
  map        : key -> (key, 1)
  reduceByKey: add up the 1s per (term, year)  (millions of keys -> the biggest shuffle)
  filter     : drop rare rows (count < --min-count), keep the yearly AI totals
  toLocalIterator: stream the result to the driver one partition at a time
                   (prefetch: the next partition is fetched while the current one is written)

Run inside the master container, e.g.:
  spark-submit --py-files jobs/logic.py jobs/terms_spark.py \
      --input hdfs://master:9000/data/sample.jsonl --output results/terms_spark.tsv
"""
import argparse
import os
import sys
import time
from operator import add

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logic  # noqa: E402

from pyspark import SparkConf, SparkContext  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True, help="e.g. hdfs://master:9000/data/sample.jsonl")
    ap.add_argument("--output", default="results/terms_spark.tsv")
    ap.add_argument("--stopwords", default="config/stopwords.txt")
    ap.add_argument("--min-count", type=int, default=3,
                    help="drop (term, year) rows used by fewer papers than this")
    ap.add_argument("--partitions", type=int, default=None,
                    help="minimum number of input partitions. Default: one per HDFS block, which keeps "
                         "data locality; other values can split blocks and lose locality")
    args = ap.parse_args()

    t_start = time.time()
    sc = SparkContext(conf=SparkConf().setAppName("arxiv-terms"))
    sc.setLogLevel("WARN")
    stopwords = logic.load_stopwords(args.stopwords)  # sent to workers with the tasks
    min_count, all_ai = args.min_count, logic.ALL_AI

    t_job = time.time()
    lines = sc.textFile(args.input, minPartitions=args.partitions)
    counts = (lines.map(logic.parse_record)
                   .flatMap(lambda rec: logic.term_keys(rec, stopwords))
                   .map(lambda key: (key, 1))
                   .reduceByKey(add)
                   .filter(lambda kv: kv[1] >= min_count or kv[0][0] == all_ai))
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    rows = logic.write_term_counts(counts.toLocalIterator(prefetchPartitions=True), args.output, min_count)
    t_end = time.time()

    print("partitions=%d rows=%d output=%s" % (lines.getNumPartitions(), rows, args.output))
    print("JOB_TIME_SECONDS=%.2f" % (t_end - t_job))
    print("TOTAL_TIME_SECONDS=%.2f" % (t_end - t_start))
    sc.stop()


if __name__ == "__main__":
    main()
