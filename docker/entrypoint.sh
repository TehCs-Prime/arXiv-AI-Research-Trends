#!/usr/bin/env bash
# Starts a node of the cluster.
#   master : HDFS NameNode + Spark Master   (manages only, does no computation)
#   worker : HDFS DataNode + Spark Worker   (stores data blocks + runs tasks)
#   anything else is run as a plain command (e.g. bash, spark-submit).
#
# All settings come from environment variables (set in docker-compose.yml),
# so the same image is used on one laptop or across several machines.
set -euo pipefail

ROLE="${1:-master}"
MASTER_HOST="${MASTER_HOST:-master}"
HDFS_REPLICATION="${HDFS_REPLICATION:-1}"
SPARK_WORKER_CORES="${SPARK_WORKER_CORES:-2}"
SPARK_WORKER_MEMORY="${SPARK_WORKER_MEMORY:-1g}"

write_hadoop_conf() {
  cat > "${HADOOP_CONF_DIR}/core-site.xml" <<EOF
<?xml version="1.0"?>
<configuration>
  <property><name>fs.defaultFS</name><value>hdfs://${MASTER_HOST}:9000</value></property>
</configuration>
EOF

  cat > "${HADOOP_CONF_DIR}/hdfs-site.xml" <<EOF
<?xml version="1.0"?>
<configuration>
  <property><name>dfs.replication</name><value>${HDFS_REPLICATION}</value></property>
  <property><name>dfs.namenode.name.dir</name><value>file:///data/hdfs/namenode</value></property>
  <property><name>dfs.datanode.data.dir</name><value>file:///data/hdfs/datanode</value></property>
  <!-- listen on all interfaces so the host and other containers/machines can reach it -->
  <property><name>dfs.namenode.rpc-bind-host</name><value>0.0.0.0</value></property>
  <property><name>dfs.namenode.http-bind-host</name><value>0.0.0.0</value></property>
  <property><name>dfs.namenode.datanode.registration.ip-hostname-check</name><value>false</value></property>
  <!-- course project: no HDFS user permissions -->
  <property><name>dfs.permissions.enabled</name><value>false</value></property>
  <property><name>dfs.webhdfs.enabled</name><value>true</value></property>
  <!-- notice stopped workers quickly (bench changes the worker count):
       a DataNode is "stale" after 30 s without heartbeat and reads avoid it;
       it is "dead" after 2 x 15 s + 10 x 3 s = 60 s (default: 10.5 min) -->
  <property><name>dfs.namenode.heartbeat.recheck-interval</name><value>15000</value></property>
  <property><name>dfs.namenode.stale.datanode.interval</name><value>30000</value></property>
  <property><name>dfs.namenode.avoid.read.stale.datanode</name><value>true</value></property>
</configuration>
EOF
}

# Keep the HDFS daemons' Java heaps small so most of a worker's RAM goes to Spark.
export HDFS_NAMENODE_OPTS="${HDFS_NAMENODE_OPTS:--Xmx512m}"
export HDFS_DATANODE_OPTS="${HDFS_DATANODE_OPTS:--Xmx256m}"

write_hadoop_conf

case "${ROLE}" in
  master)
    if [ ! -d /data/hdfs/namenode/current ]; then
      echo "[entrypoint] First start: formatting HDFS NameNode"
      hdfs namenode -format -nonInteractive -clusterId arxiv-cluster
    fi
    echo "[entrypoint] Starting HDFS NameNode"
    hdfs namenode &
    echo "[entrypoint] Starting Spark Master on ${MASTER_HOST}:7077"
    spark-class org.apache.spark.deploy.master.Master \
      --host "${MASTER_HOST}" --port 7077 --webui-port 8080 &
    echo "[entrypoint] Starting Spark History Server on port 18080"
    mkdir -p /data/hdfs/spark-events
    spark-class org.apache.spark.deploy.history.HistoryServer &
    ;;
  worker)
    echo "[entrypoint] Starting HDFS DataNode"
    hdfs datanode &
    echo "[entrypoint] Starting Spark Worker (${SPARK_WORKER_CORES} cores, ${SPARK_WORKER_MEMORY}) -> spark://${MASTER_HOST}:7077"
    # --host: register under the same name the HDFS DataNode uses (the hostname,
    # e.g. worker1), so Spark can match tasks to the worker that stores the block
    # ("data locality"). With the default (IP address) every task ran as locality ANY.
    WORKER_HOST="${WORKER_HOST:-$(hostname)}"
    # Cloud VMs (docker-compose.cloud.yml sets WORKER_HOST=reverse-dns): Spark's driver turns each
    # HDFS block location (an IP) into a name with a reverse DNS lookup, which on Azure gives
    # worker1.internal.cloudapp.net. The worker must register under exactly that name, otherwise
    # the input stage runs as locality ANY (seen on Azure 7 Dec 2026; reads stayed local, label wrong).
    if [ "${WORKER_HOST}" = "reverse-dns" ]; then
      ip="$(hostname -I | awk '{print $1}')"
      WORKER_HOST="$(getent hosts "${ip}" | awk '{print $2}')"
      WORKER_HOST="${WORKER_HOST:-$(hostname)}"
    fi
    spark-class org.apache.spark.deploy.worker.Worker \
      --host "${WORKER_HOST}" \
      --cores "${SPARK_WORKER_CORES}" --memory "${SPARK_WORKER_MEMORY}" \
      --webui-port 8081 "spark://${MASTER_HOST}:7077" &
    ;;
  *)
    exec "$@"
    ;;
esac

# If either daemon stops, stop the container so `docker ps` shows the problem.
wait -n
echo "[entrypoint] A daemon exited; stopping container" >&2
exit 1
