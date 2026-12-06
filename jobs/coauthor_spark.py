"""Job 2 on Spark: how many AI papers each pair of authors wrote together.

MapReduce with the RDD API:
  textFile   : each worker reads its own blocks of the input file from HDFS
  map        : line -> paper (dict)
  flatMap    : paper -> [(author_a, author_b), ...]   (logic.author_pairs, max 30 authors)
  map        : pair -> (pair, 1)
  reduceByKey: add up the 1s per pair
  filter     : keep pairs with count >= --min-count
  toLocalIterator: stream the result to the driver one partition at a time
                   (it can be millions of rows, too big to collect() at once;
                   prefetch: the next partition is fetched while the current one is written)

Run inside the master container, e.g.:
  spark-submit --py-files jobs/logic.py jobs/coauthor_spark.py \
      --input hdfs://master:9000/data/sample.jsonl --output results/coauthor_spark.tsv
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
    ap.add_argument("--output", default="results/coauthor_spark.tsv")
    ap.add_argument("--min-count", type=int, default=1,
                    help="only output pairs with at least this many joint papers")
    ap.add_argument("--max-authors", type=int, default=logic.MAX_AUTHORS)
    ap.add_argument("--partitions", type=int, default=None,
                    help="minimum number of input partitions. Default: one per HDFS block, which keeps "
                         "data locality; other values can split blocks and lose locality")
    args = ap.parse_args()

    t_start = time.time()
    sc = SparkContext(conf=SparkConf().setAppName("arxiv-coauthor"))
    sc.setLogLevel("WARN")
    max_authors, min_count = args.max_authors, args.min_count

    t_job = time.time()
    lines = sc.textFile(args.input, minPartitions=args.partitions)
    counts = (lines.map(logic.parse_record)
                   .flatMap(lambda rec: logic.author_pairs(rec, max_authors))
                   .map(lambda pair: (pair, 1))
                   .reduceByKey(add)
                   .filter(lambda kv: kv[1] >= min_count))
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    rows = logic.write_pair_counts(counts.toLocalIterator(prefetchPartitions=True), args.output, min_count)
    t_end = time.time()

    print("partitions=%d pairs=%d output=%s" % (lines.getNumPartitions(), rows, args.output))
    print("JOB_TIME_SECONDS=%.2f" % (t_end - t_job))
    print("TOTAL_TIME_SECONDS=%.2f" % (t_end - t_start))
    sc.stop()


if __name__ == "__main__":
    main()
