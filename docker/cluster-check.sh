#!/usr/bin/env bash
# Proof that the install works. Run inside the master container:
#   docker compose exec master bash /opt/work/docker/cluster-check.sh
# 1) HDFS: list live DataNodes, write + read a file
# 2) Spark: run Spark's built-in example jobs on the workers
set -euo pipefail
EX="${SPARK_HOME}/examples/src/main/python"

echo "===== Versions ====="
java -version 2>&1 | head -1
hadoop version | head -1
spark-submit --version 2>&1 | grep -m1 -o 'version [0-9.]*' | sed 's/^/Spark /'
python3 --version

echo; echo "===== HDFS: live DataNodes ====="
hdfs dfsadmin -report | grep -E '^(Live datanodes|Name:|Hostname:|Configured Capacity:)'

echo; echo "===== HDFS: put a test file ====="
hdfs dfs -mkdir -p /test
hdfs dfs -put -f "${SPARK_HOME}/README.md" /test/README.md
hdfs dfs -ls /test

echo; echo "===== Spark example 1: SparkPi (Scala, built-in) ====="
time run-example --master spark://master:7077 SparkPi 100 2>&1 | grep -E 'Pi is roughly'

echo; echo "===== Spark example 2: pi.py (PySpark, runs Python on the workers) ====="
time spark-submit --master spark://master:7077 "${EX}/pi.py" 20 2>&1 | grep -E 'Pi is roughly'

echo; echo "===== Spark example 3: wordcount.py reading from HDFS ====="
time spark-submit --master spark://master:7077 "${EX}/wordcount.py" hdfs://master:9000/test/README.md 2>&1 \
  | grep -E '^(Spark|the|and|a|of): ' | head -5

echo; echo "CLUSTER CHECK PASSED"
