"""Job 1 on Spark: how many AI papers mention each topic, per month.

MapReduce with the RDD API:
  textFile   : each worker reads its own blocks of the input file from HDFS
  map        : line -> paper (dict)
  flatMap    : paper -> [(topic, month), ...]       (logic.topic_keys)
  map        : key -> (key, 1)
  reduceByKey: add up the 1s per key (partial sums on each worker, then a shuffle)
  collect    : the small result (~20 topics x ~400 months) comes back to the driver

Run inside the master container, e.g.:
  spark-submit --py-files jobs/logic.py jobs/topics_spark.py \
      --input hdfs://master:9000/data/sample.jsonl --output results/topics_spark.tsv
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
    ap.add_argument("--output", default="results/topics_spark.tsv")
    ap.add_argument("--topics", default="config/topics.json")
    ap.add_argument("--partitions", type=int, default=None,
                    help="minimum number of input partitions. Default: one per HDFS block, which keeps "
                         "data locality; other values can split blocks and lose locality")
    args = ap.parse_args()

    t_start = time.time()
    sc = SparkContext(conf=SparkConf().setAppName("arxiv-topics"))
    sc.setLogLevel("WARN")
    matcher = logic.build_matcher(logic.load_topics(args.topics))  # sent to workers with the tasks

    t_job = time.time()
    lines = sc.textFile(args.input, minPartitions=args.partitions)
    counts = (lines.map(logic.parse_record)
                   .flatMap(lambda rec: logic.topic_keys(rec, matcher))
                   .map(lambda key: (key, 1))
                   .reduceByKey(add)
                   .collect())
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    logic.write_topic_counts(counts, args.output)
    t_end = time.time()

    print("partitions=%d keys=%d output=%s" % (lines.getNumPartitions(), len(counts), args.output))
    print("JOB_TIME_SECONDS=%.2f" % (t_end - t_job))      # reading + computing + writing
    print("TOTAL_TIME_SECONDS=%.2f" % (t_end - t_start))  # + Spark start-up
    sc.stop()


if __name__ == "__main__":
    main()
