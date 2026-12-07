#!/usr/bin/env python3
"""run.py: one-command control for the arXiv AI-trends Spark cluster.

Needs only Docker (Desktop) and Python 3 (standard library). Works on Windows,
macOS and Linux. Run `python run.py <command> --help` for the options.

  python run.py smoke                          quick end-to-end test (run this first)
  python run.py up --workers 2                 start master + 2 workers
  python run.py status                         what is running, what data is loaded
  python run.py down                           stop the cluster (data is kept)
  python run.py download --dest ../data        download the Kaggle arXiv dataset
  python run.py sample --data FILE --percent 1 10 25 50
  python run.py load --data FILE [FILE ...]    copy data into the cluster (HDFS)
  python run.py job topics|coauthor|terms --dataset NAME
  python run.py baseline topics|coauthor|terms --dataset NAME
  python run.py verify --dataset NAME          Spark output == serial output?
  python run.py bench --workers 1 2 3 4 --repeats 3 --dataset NAME
  python run.py plots                          charts + tables -> results/charts/

Multi-machine (one VM per role, README section 7):
  python3 run.py cloud master                  on the VM named "master"
  python3 run.py cloud worker                  on each worker VM
  (then every command above runs on the master VM as usual)
"""
import argparse
import csv
import datetime
import json
import math
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(ROOT, "results")
LOGS = os.path.join(RESULTS, "logs")
JOBS = ["topics", "coauthor", "terms"]
MAX_WORKERS = 4
KAGGLE_PAGE = "https://www.kaggle.com/datasets/Cornell-University/arxiv"
KAGGLE_DOWNLOAD = "https://www.kaggle.com/api/v1/datasets/download/Cornell-University/arxiv"
DATA_VERSION = "315"  # Kaggle version all our results use (3,283,256 papers); Kaggle adds a new one every week
DATA_FILE = "arxiv-metadata-oai-snapshot.json"
CLOUD_ROLE_FILE = os.path.join(ROOT, ".cloud-role")
CLOUD_COMPOSE = "docker-compose.cloud.yml"


def cloud_role():
    """'master' or 'worker' on a multi-machine VM (set by `run.py cloud`), else None."""
    try:
        with open(CLOUD_ROLE_FILE, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None

# Defaults sized for a 16 GB laptop (see README for hardware advice).
DEFAULTS = {"worker_cpus": "2", "worker_mem": "2560m", "worker_cores": "2",
            "worker_spark_mem": "1g", "block_size": "32m"}


# --------------------------------------------------------------------------- helpers

def say(msg=""):
    print(msg, flush=True)


def die(msg):
    say("ERROR: " + msg)
    sys.exit(1)


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def docker_ok():
    if not shutil.which("docker"):
        die("the 'docker' command was not found. Install Docker Desktop and open a new terminal.")
    r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        die("Docker is installed but not running. Start Docker Desktop and wait for 'Engine running'.")


def compose(args, env=None, capture=False, check=True):
    """Run `docker compose <args>` in the repo folder (argument list, no shell)."""
    full_env = dict(os.environ)
    full_env.update(env or {})
    files = []
    if cloud_role():   # multi-machine VM; ARXIV_COMPOSE_FILE overrides it only for testing
        files = ["-f", os.environ.get("ARXIV_COMPOSE_FILE", CLOUD_COMPOSE)]
    r = subprocess.run(["docker", "compose"] + files + args, cwd=ROOT, env=full_env,
                       capture_output=capture, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        if capture:
            say((r.stdout or "") + (r.stderr or ""))
        die("docker compose %s failed (exit %d)" % (" ".join(args[:3]), r.returncode))
    return r


def in_master(cmd, capture=True, check=True):
    """Run a bash command inside the master container."""
    return compose(["exec", "-T", "master", "bash", "-c", cmd], capture=capture, check=check)


def http_json(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def spark_alive_workers():
    """Asked from INSIDE the master (not via a Windows/macOS port), so it also works
    when Docker Desktop's port forwarding is broken and on the multi-machine setup."""
    r = in_master("curl -s -m 5 http://localhost:8080/json/", check=False)
    try:
        return int(json.loads(r.stdout).get("aliveworkers", 0))
    except (ValueError, TypeError, AttributeError):
        return None


def spark_worker_list():
    """Alive Spark workers as dicts (host, cores, memory ...) from the master's JSON page."""
    r = in_master("curl -s -m 5 http://localhost:8080/json/", check=False)
    try:
        return [w for w in json.loads(r.stdout).get("workers", []) if w.get("state") == "ALIVE"]
    except (ValueError, TypeError, AttributeError):
        return []


def hdfs_live_datanodes():
    r = in_master("hdfs dfsadmin -report -live 2>/dev/null | grep -m1 'Live datanodes'", check=False)
    m = re.search(r"Live datanodes \((\d+)\)", r.stdout or "")
    return int(m.group(1)) if m else None


def wait_for(what, test, timeout=300, every=3):
    t0 = time.time()
    shown = False
    while time.time() - t0 < timeout:
        if test():
            if shown:
                say(" ok")
            return
        if not shown:
            sys.stdout.write("  waiting for %s ..." % what)
            shown = True
        sys.stdout.write(".")
        sys.stdout.flush()
        time.sleep(every)
    say("")
    die("timed out waiting for %s (see `docker compose logs`)" % what)


def running_workers():
    r = compose(["ps", "--status", "running", "--services"], capture=True, check=False)
    return sorted(s for s in (r.stdout or "").split() if s.startswith("worker"))


def worker_env(a):
    return {"WORKER_CPUS": a.worker_cpus, "WORKER_MEM_LIMIT": a.worker_mem,
            "WORKER_CORES": a.worker_cores, "WORKER_SPARK_MEMORY": a.worker_spark_mem}


def dataset_name(path):
    name = os.path.basename(path)
    for ext in (".jsonl", ".json"):
        if name.endswith(ext):
            name = name[: -len(ext)]
    if name == DATA_FILE[:-5]:
        name = "full"
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def hdfs_datasets():
    r = in_master("hdfs dfs -ls /data 2>/dev/null", check=False)
    out = {}
    for line in (r.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[-1].endswith(".jsonl"):
            out[os.path.basename(parts[-1])[:-6]] = (int(parts[4]), parts[1])  # size, replication
    return out


def require_dataset(name):
    ds = hdfs_datasets()
    if name not in ds:
        die("dataset '%s' is not loaded. Loaded: %s. Use `python run.py load --data FILE`."
            % (name, ", ".join(sorted(ds)) or "none"))
    return ds[name]


def save_log(name, text):
    os.makedirs(LOGS, exist_ok=True)
    path = os.path.join(LOGS, "%s-%s.log" % (stamp(), name))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def parse_times(text):
    job = re.search(r"JOB_TIME_SECONDS=([\d.]+)", text or "")
    total = re.search(r"TOTAL_TIME_SECONDS=([\d.]+)", text or "")
    return (float(job.group(1)) if job else None, float(total.group(1)) if total else None)


def memory_check(workers, worker_mem):
    r = subprocess.run(["docker", "info", "--format", "{{.MemTotal}}"], capture_output=True, text=True)
    try:
        have = int(r.stdout.strip()) / 2**30
    except ValueError:
        return
    per = int(re.sub(r"\D", "", worker_mem)) / (1024.0 if worker_mem.lower().endswith("m") else 1.0)
    # master ~2 GB; a worker peaked at ~1 GB on the 10% sample and is capped by its
    # container limit; allow up to 2.2 GB each for full-size data.
    need = 2.0 + workers * min(per, 2.2)
    if need > have:
        say("WARNING: Docker has %.1f GB RAM; %d workers may need about %.1f GB. Jobs could fail.\n"
            "         Give Docker more memory (see README: 'WSL memory') or use fewer workers."
            % (have, workers, need))


# --------------------------------------------------------------------------- cluster

def cmd_up(a, quiet=False):
    docker_ok()
    if cloud_role():
        return cloud_up(a, quiet)
    n = a.workers
    if not 1 <= n <= MAX_WORKERS:
        die("--workers must be 1..%d" % MAX_WORKERS)
    memory_check(n, a.worker_mem)
    wanted = ["worker%d" % i for i in range(1, n + 1)]
    extra = [w for w in running_workers() if w not in wanted]
    if extra:
        say("Stopping %s ..." % ", ".join(extra))
        compose(["rm", "-s", "-f"] + extra, capture=True)
    say("Starting master + %d worker(s) (each: %s CPUs, %s RAM, Spark %s cores / %s) ..."
        % (n, a.worker_cpus, a.worker_mem, a.worker_cores, a.worker_spark_mem))
    compose(["up", "-d", "master"] + wanted, env=worker_env(a), capture=True)
    wait_ready(n)
    if not quiet:
        say("Cluster ready: Spark Master UI http://localhost:8080 | HDFS UI http://localhost:9870 "
            "| finished jobs http://localhost:18080")


def wait_master():
    wait_for("HDFS NameNode", lambda: in_master("hdfs dfsadmin -safemode get", check=False).returncode == 0)
    wait_for("HDFS to leave safe mode",
             lambda: "OFF" in (in_master("hdfs dfsadmin -safemode get", check=False).stdout or ""))


def wait_ready(n):
    wait_master()
    wait_for("%d HDFS DataNode(s)" % n, lambda: hdfs_live_datanodes() == n)
    wait_for("%d Spark worker(s)" % n, lambda: spark_alive_workers() == n)


# --------------------------------------------------------------------------- multi-machine

def cloud_up(a, quiet=False):
    """Multi-machine: the workers run on other VMs, so `up` only makes sure the master runs
    and waits until at least N worker VMs have joined (HDFS and Spark)."""
    if cloud_role() != "master":
        die("this VM is a worker. Run this command on the master VM.")
    compose(["up", "-d", "master"], capture=True)
    n = a.workers
    wait_master()
    wait_for("%d worker VM(s) to join (on each: python3 run.py cloud worker)" % n,
             lambda: (hdfs_live_datanodes() or 0) >= n and (spark_alive_workers() or 0) >= n, timeout=600)
    if not quiet:
        say("Cluster ready. Workers: %s" % ", ".join(sorted(w["host"].split(".")[0] for w in spark_worker_list())))


def cmd_cloud(a):
    docker_ok()
    if a.role == "off":
        if cloud_role():
            compose(["--profile", "tools", "down"])
            os.remove(CLOUD_ROLE_FILE)
        say("This computer is back in single-machine mode.")
        return
    me = socket.gethostname().split(".")[0]
    if a.role == "master" and me != a.master:
        die("this VM is named '%s'. The master VM must be named '%s': Spark and HDFS find it by that name."
            % (me, a.master))
    if a.role == "worker" and me == a.master:
        die("this VM is the master ('%s'). Run `python3 run.py cloud master` here instead." % me)
    try:
        ip = socket.gethostbyname(a.master)
    except OSError:
        die("cannot find '%s' on the network. Are all VMs in the same virtual network, "
            "and is the master VM named '%s'?" % (a.master, a.master))
    if ip.startswith("127."):
        die("'%s' points to %s (this computer itself), so other VMs could not reach it.\n"
            "       Remove that line from /etc/hosts:  sudo sed -i '/^127\\.0\\.1\\.1/d' /etc/hosts"
            % (a.master, ip))
    with open(CLOUD_ROLE_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(a.role + "\n")
    say("This VM: %s, role: %s. Master '%s' is at %s." % (me, a.role, a.master, ip))
    say("Building the image (first time 5-10 min) ...")
    if a.role == "master":
        compose(["build", "master"])
        compose(["up", "-d", "master"], capture=True)
        wait_master()
        say("\nMaster ready. Now on EACH worker VM run:  python3 run.py cloud worker\n"
            "Then, here on the master:                 python3 run.py status")
    else:
        compose(["build", "worker"])
        compose(["up", "-d", "worker"], capture=True,
                env={"MASTER_HOST": a.master, "WORKER_CORES": a.worker_cores,
                     "WORKER_SPARK_MEMORY": a.worker_spark_mem})
        say("\nWorker '%s' started (%s Spark cores). It joins the master by itself.\n"
            "Check on the master VM:  python3 run.py status" % (me, a.worker_cores))


def cmd_down(a):
    docker_ok()
    if a.wipe:
        say("Stopping the cluster and DELETING all HDFS data and loaded datasets ...")
        compose(["--profile", "tools", "down", "-v"])
    else:
        say("Stopping the cluster (HDFS data and datasets are kept) ...")
        compose(["--profile", "tools", "down"])


def cmd_status(a):
    docker_ok()
    compose(["ps"])
    if cloud_role() == "worker":
        say("\nThis VM is a worker of the multi-machine cluster. See the whole cluster on the master VM:"
            " python3 run.py status")
        return
    if "master" not in (compose(["ps", "--status", "running", "--services"], capture=True).stdout or ""):
        say("\nThe cluster is not running. Start it with: %s"
            % ("python3 run.py cloud master" if cloud_role() else "python run.py up --workers 2"))
        return
    say("\nSpark alive workers : %s  (%s)" % (spark_alive_workers(),
                                            ", ".join(sorted(w["host"].split(".")[0] for w in spark_worker_list()))))
    say("HDFS live DataNodes : %s" % hdfs_live_datanodes())
    ds = hdfs_datasets()
    say("Datasets in HDFS    : %s" % (", ".join("%s (%.1f MB, replication %s)" % (k, v[0] / 1e6, v[1])
                                                for k, v in sorted(ds.items())) or "none"))


# --------------------------------------------------------------------------- data

def cmd_download(a):
    dest = os.path.abspath(a.dest)
    os.makedirs(dest, exist_ok=True)
    zpath = os.path.join(dest, "arxiv.zip")
    jpath = os.path.join(dest, DATA_FILE)
    if os.path.exists(jpath):
        say("Already there: %s" % jpath)
        return
    url = KAGGLE_DOWNLOAD if a.version == "latest" else "%s?datasetVersionNumber=%s" % (KAGGLE_DOWNLOAD, a.version)
    say("Downloading the arXiv dataset, Kaggle version %s (~1.9 GB, no login needed)\n  %s\n  -> %s"
        % (a.version, KAGGLE_PAGE, zpath))
    req = urllib.request.Request(url, headers={"User-Agent": "arxiv-trends-run.py"})
    with urllib.request.urlopen(req) as r, open(zpath + ".part", "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done, last = 0, 0
        while True:
            chunk = r.read(8 * 2**20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if time.time() - last > 5:
                say("  %.0f / %.0f MB" % (done / 2**20, total / 2**20))
                last = time.time()
    os.replace(zpath + ".part", zpath)
    say("Unzipping (~5.8 GB) ...")
    with zipfile.ZipFile(zpath) as z, z.open(DATA_FILE) as src, open(jpath, "wb") as dst:
        shutil.copyfileobj(src, dst, 16 * 2**20)
    with open(os.path.join(dest, "SOURCE.md"), "w", encoding="utf-8") as f:
        f.write("# Data source\n\n- arXiv Dataset (Cornell University) on Kaggle: %s\n"
                "- Kaggle version: %s\n- Downloaded %s from %s\n- Licence: CC0 Public Domain\n"
                % (KAGGLE_PAGE, a.version, datetime.date.today(), url))
    say("Done: %s (%.2f GB). You can delete arxiv.zip to save space." % (jpath, os.path.getsize(jpath) / 1e9))


def cmd_sample(a):
    if not os.path.exists(a.data):
        die("file not found: %s" % a.data)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "make_sample.py"), "--input", a.data,
                    "--percents"] + [str(p) for p in a.percent], check=True)


def cmd_load(a):
    docker_ok()
    for path in a.data:
        if not os.path.isfile(path):
            die("file not found: %s" % path)
    live = hdfs_live_datanodes()
    if not live:
        die("the cluster is not running. Start it first: python run.py up --workers 4")
    rep = a.replication or live
    if rep < (len(spark_worker_list()) if cloud_role() else MAX_WORKERS):
        say("NOTE: replication %d. Every worker should hold every block for fair benchmarks, so load\n"
            "      while ALL the workers you will benchmark with are running (e.g. up --workers 4)."
            % rep)
    master = compose(["ps", "-q", "master"], capture=True).stdout.strip()
    for path in a.data:
        name = dataset_name(path)
        size = os.path.getsize(path)
        say("\n[%s] %s (%.1f MB) -> hdfs:/data/%s.jsonl  (replication %d, block size %s)"
            % (name, path, size / 1e6, name, rep, a.block_size))
        say("  HDFS will use about %.1f GB of disk in total (size x replication)." % (size * rep / 1e9))
        t0 = time.time()
        # 1) bulk copy into the master's container-local volume (fast; also used by the serial baseline)
        in_master("mkdir -p /data/datasets")
        subprocess.run(["docker", "cp", path, "%s:/data/datasets/%s.jsonl" % (master, name)], check=True)
        t1 = time.time()
        # 2) put into HDFS from there
        in_master("hdfs dfs -mkdir -p /data && hdfs dfs -D dfs.replication=%d -D dfs.blocksize=%s "
                  "-put -f /data/datasets/%s.jsonl /data/%s.jsonl" % (rep, a.block_size, name, name))
        t2 = time.time()
        r = in_master("hdfs fsck /data/%s.jsonl 2>/dev/null | grep -E 'Total blocks|Status'" % name)
        say("  copy %.0f s, HDFS put %.0f s. %s" % (t1 - t0, t2 - t1, " ".join((r.stdout or "").split())))
    say("\nLoaded. Next: python run.py verify --dataset %s" % dataset_name(a.data[-1]))


# --------------------------------------------------------------------------- jobs

def spark_job(job, dataset, output, extra="", conf=""):
    """Run one Spark job via spark-submit in the master. Returns (job_s, total_s, log_text).
    conf: extra spark-submit options, e.g. '--conf spark.cores.max=4'."""
    cmd = ("cd /opt/work && spark-submit %s --py-files jobs/logic.py jobs/%s_spark.py "
           "--input hdfs://master:9000/data/%s.jsonl --output %s %s" % (conf, job, dataset, output, extra))
    r = in_master(cmd, check=False)
    text = (r.stdout or "") + (r.stderr or "")
    j, t = parse_times(text)
    if r.returncode != 0 or j is None:
        path = save_log("FAILED-spark-%s-%s" % (job, dataset), text)
        die("Spark job '%s' failed. Full log: %s" % (job, path))
    return j, t, text


def serial_job(job, dataset, output, cpus="1"):
    """Run the single-computer version in the 1-CPU 'serial' container."""
    r = compose(["run", "--rm", "--no-deps", "-T", "serial", "python3", "jobs/serial.py", "--job", job,
                 "--input", "/data/datasets/%s.jsonl" % dataset, "--output", output],
                env={"SERIAL_CPUS": cpus}, capture=True, check=False)
    text = (r.stdout or "") + (r.stderr or "")
    j, _ = parse_times(text)
    if r.returncode != 0 or j is None:
        path = save_log("FAILED-serial-%s-%s" % (job, dataset), text)
        die("serial job '%s' failed. Full log: %s" % (job, path))
    return j, text


def show_lines(text):
    for line in text.splitlines():
        if re.match(r"^(partitions|keys|pairs|rows)=|^(JOB|TOTAL)_TIME", line):
            say("  " + line)


def cmd_job(a):
    docker_ok()
    require_dataset(a.dataset)
    out = "results/%s/%s_spark.tsv" % (a.dataset, a.job)
    say("Spark job '%s' on dataset '%s' with %s worker(s) ... (watch: http://localhost:4040)"
        % (a.job, a.dataset, spark_alive_workers()))
    j, t, text = spark_job(a.job, a.dataset, out)
    show_lines(text)
    say("Output: %s   Log: %s" % (out, save_log("spark-%s-%s" % (a.job, a.dataset), text)))


def cmd_baseline(a):
    docker_ok()
    require_dataset(a.dataset)
    out = "results/%s/%s_serial.tsv" % (a.dataset, a.job)
    say("Serial (1 CPU, no Spark) job '%s' on dataset '%s' ..." % (a.job, a.dataset))
    j, text = serial_job(a.job, a.dataset, out)
    show_lines(text)
    say("Output: %s   Log: %s" % (out, save_log("serial-%s-%s" % (a.job, a.dataset), text)))


def same_rows(path_a, path_b):
    with open(path_a, encoding="utf-8") as fa, open(path_b, encoding="utf-8") as fb:
        a, b = fa.read().splitlines(), fb.read().splitlines()
    if a[:1] != b[:1]:
        return False, len(a) - 1
    return sorted(a[1:]) == sorted(b[1:]), len(a) - 1


def cmd_verify(a):
    docker_ok()
    require_dataset(a.dataset)
    lines, ok_all = [], True
    for job in a.jobs:
        sp = "results/%s/%s_spark.tsv" % (a.dataset, job)
        se = "results/%s/%s_serial.tsv" % (a.dataset, job)
        say("[%s] Spark ..." % job)
        j1, _, _ = spark_job(job, a.dataset, sp)
        say("[%s] serial ..." % job)
        j2, _ = serial_job(job, a.dataset, se)
        ok, n = same_rows(os.path.join(ROOT, sp), os.path.join(ROOT, se))
        ok_all &= ok
        lines.append("%-9s %-9s rows=%-9d spark %.1f s   serial %.1f s"
                     % (job, "IDENTICAL" if ok else "DIFFERENT", n, j1, j2))
    report = "verify dataset=%s workers=%s\n%s\nRESULT: %s\n" % (
        a.dataset, spark_alive_workers(), "\n".join(lines), "PASS" if ok_all else "FAIL")
    say("\n" + report)
    with open(os.path.join(RESULTS, a.dataset, "verify.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    if not ok_all:
        sys.exit(1)


# --------------------------------------------------------------------------- benchmark

BENCH_FIELDS = ["timestamp", "label", "mode", "job", "dataset", "dataset_mb", "workers",
                "cores_per_worker", "total_cores", "repeat", "job_seconds", "total_seconds"]


def cmd_bench(a):
    docker_ok()
    os.makedirs(RESULTS, exist_ok=True)
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    new = not os.path.exists(out)
    label = a.label or platform.node() or "machine"
    workers = sorted(set(a.workers), reverse=True)
    if max(workers) > MAX_WORKERS and not cloud_role():
        die("--workers values must be 1..%d" % MAX_WORKERS)
    a.workers = max(workers)
    cmd_up(a, quiet=True)                                   # make sure the data is reachable
    sizes = {}
    for ds in a.dataset:
        size, rep = require_dataset(ds)
        sizes[ds] = size / 1e6
        if rep != "-" and rep.isdigit() and int(rep) < max(workers):
            say("WARNING: '%s' has replication %s < %d workers: some reads will not be local."
                % (ds, rep, max(workers)))
    runs = len(a.dataset) * len(a.jobs) * a.repeats * (len(workers) + (0 if a.no_serial else 1))
    say("Benchmark '%s': datasets %s, jobs %s, workers %s, %d repeats -> %d runs. Results: %s"
        % (label, a.dataset, a.jobs, workers, a.repeats, runs, out))

    with open(out, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=BENCH_FIELDS)
        if new:
            w.writeheader()

        def record(**row):
            row.update(timestamp=datetime.datetime.now().isoformat(timespec="seconds"), label=label)
            w.writerow(row)
            f.flush()
            say("  %-6s %-8s %-12s workers=%s repeat=%d  %s s" % (
                row["mode"], row["job"], row["dataset"], row["workers"], row["repeat"], row["job_seconds"]))

        if not a.no_serial:
            say("\n== serial baseline (1 CPU)")
            for ds in a.dataset:
                for job in a.jobs:
                    for r in range(1, a.repeats + 1):
                        j, _ = serial_job(job, ds, "/tmp/bench_out.tsv")
                        record(mode="serial", job=job, dataset=ds, dataset_mb="%.1f" % sizes[ds],
                               workers=0, cores_per_worker=1, total_cores=1, repeat=r,
                               job_seconds="%.2f" % j, total_seconds="%.2f" % j)
        for n in workers:
            a.workers = n
            say("\n== Spark with %d worker(s)" % n)
            conf, cores = "", int(a.worker_cores)
            if cloud_role():
                # Worker VMs cannot be switched off from here: keep them all joined and let Spark
                # use n of them (one executor per worker VM, all its cores).
                cores = min(int(w["cores"]) for w in spark_worker_list())
                conf = "--conf spark.executor.cores=%d --conf spark.cores.max=%d" % (cores, n * cores)
                say("  (multi-machine: %s)" % conf)
            else:
                cmd_up(a, quiet=True)
            for ds in a.dataset:
                for job in a.jobs:
                    for r in range(1, a.repeats + 1):
                        j, t, _ = spark_job(job, ds, "/tmp/bench_out.tsv", conf=conf)
                        record(mode="spark", job=job, dataset=ds, dataset_mb="%.1f" % sizes[ds],
                               workers=n, cores_per_worker=cores,
                               total_cores=n * cores, repeat=r,
                               job_seconds="%.2f" % j, total_seconds="%.2f" % t)
    say("\nBenchmark finished. Results appended to %s\nNext: python run.py plots" % out)


# --------------------------------------------------------------------------- smoke / plots

def cmd_smoke(a):
    say("== 1/5 unit tests (on this computer, no Docker)")
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT)
    if r.returncode != 0:
        die("unit tests failed")
    docker_ok()
    say("\n== 2/5 build image + start cluster with 2 workers (first build: ~5-10 min)")
    compose(["build", "master"])
    a.workers = 2
    cmd_up(a)
    say("\n== 3/5 load the tiny test dataset")
    a.data, a.replication = [os.path.join(ROOT, "tests", "fixtures", "tiny.jsonl")], None
    cmd_load(a)
    say("\n== 4/5 run all jobs on Spark and serially, compare")
    a.dataset, a.jobs = "tiny", JOBS
    cmd_verify(a)
    say("\n== 5/5 make the charts (tiny data, so the charts are nearly empty: this only tests the tools)")
    a.bench = None
    cmd_plots(a)
    say("\nSMOKE TEST PASSED: the cluster works on this computer.")


def cmd_plots(a):
    """Charts run inside the image (pandas/matplotlib/networkx), not on the host."""
    docker_ok()
    args = ["run", "--rm", "--no-deps", "-T", "serial", "python3", "analysis/plots.py"]
    if a.dataset:
        args += ["--dataset", a.dataset]
    if a.bench:
        args += ["--bench"] + [b.replace("\\", "/") for b in a.bench]
    r = compose(args, check=False)
    if r.returncode != 0:
        die("making the charts failed (see the messages above)")
    say("Charts and tables are in results/charts/")


# --------------------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(description="Control the arXiv AI-trends Spark cluster.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")

    def resources(p):
        p.add_argument("--worker-cpus", default=DEFAULTS["worker_cpus"], help="CPU limit per worker container (default 2)")
        p.add_argument("--worker-mem", default=DEFAULTS["worker_mem"], help="RAM limit per worker container (default 2560m)")
        p.add_argument("--worker-cores", default=DEFAULTS["worker_cores"], help="Spark cores per worker (default 2)")
        p.add_argument("--worker-spark-mem", default=DEFAULTS["worker_spark_mem"], help="Spark executor memory per worker (default 1g)")

    p = sub.add_parser("smoke", help="quick end-to-end test on a tiny sample (run this first)")
    resources(p)
    p.add_argument("--block-size", default=DEFAULTS["block_size"])
    p.set_defaults(fn=cmd_smoke)

    p = sub.add_parser("up", help="start master + N workers")
    p.add_argument("--workers", type=int, default=2)
    resources(p)
    p.set_defaults(fn=cmd_up)

    p = sub.add_parser("down", help="stop the cluster (data kept unless --wipe)")
    p.add_argument("--wipe", action="store_true", help="also delete HDFS data and loaded datasets")
    p.set_defaults(fn=cmd_down)

    p = sub.add_parser("status", help="show containers, workers and loaded datasets")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("download", help="download + unzip the Kaggle arXiv dataset (~1.9 GB zip, ~5.8 GB)")
    p.add_argument("--dest", default=os.path.join(ROOT, "data"), help="folder to put it in (default: ./data)")
    p.add_argument("--version", default=DATA_VERSION,
                   help="Kaggle dataset version (default %s, the one our results use; 'latest' = newest)" % DATA_VERSION)
    p.set_defaults(fn=cmd_download)

    p = sub.add_parser("sample", help="make reproducible percentage samples of the dataset")
    p.add_argument("--data", required=True, help="path to %s" % DATA_FILE)
    p.add_argument("--percent", type=float, nargs="+", default=[1, 10, 25, 50, 75])
    p.set_defaults(fn=cmd_sample)

    p = sub.add_parser("load", help="copy dataset file(s) into the cluster (HDFS)")
    p.add_argument("--data", nargs="+", required=True, help="JSON-lines file(s)")
    p.add_argument("--replication", type=int, default=None, help="copies per block (default: number of running workers)")
    p.add_argument("--block-size", default=DEFAULTS["block_size"], help="HDFS block size (default 32m)")
    p.set_defaults(fn=cmd_load)

    for name, fn, h in [("job", cmd_job, "run a Spark job"), ("baseline", cmd_baseline, "run the serial 1-CPU version")]:
        p = sub.add_parser(name, help=h)
        p.add_argument("job", choices=JOBS)
        p.add_argument("--dataset", required=True, help="name shown by `status`, e.g. sample_10pct or full")
        p.set_defaults(fn=fn)

    p = sub.add_parser("verify", help="check Spark output == serial output")
    p.add_argument("--dataset", required=True)
    p.add_argument("--jobs", nargs="+", choices=JOBS, default=JOBS)
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("bench", help="timing experiment -> results/benchmark.csv")
    p.add_argument("--workers", type=int, nargs="+", default=[1, 2, 3, 4])
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--dataset", nargs="+", required=True)
    p.add_argument("--jobs", nargs="+", choices=JOBS, default=JOBS)
    p.add_argument("--no-serial", action="store_true", help="skip the serial baseline runs")
    p.add_argument("--label", default=None, help="name for this setup, e.g. laptop-ali or 3-pcs (default: computer name)")
    p.add_argument("--out", default=os.path.join(RESULTS, "benchmark.csv"), help="CSV to append to (default results/benchmark.csv)")
    resources(p)
    p.set_defaults(fn=cmd_bench)

    p = sub.add_parser("plots", help="make all charts and tables -> results/charts/")
    p.add_argument("--dataset", default=None, help="whose job outputs to chart (default: the largest in results/)")
    p.add_argument("--bench", nargs="+", default=None,
                   help="benchmark CSV file(s) inside the repo folder, e.g. one per teammate (default results/benchmark.csv)")
    p.set_defaults(fn=cmd_plots)

    p = sub.add_parser("cloud", help="multi-machine: make this VM the master or a worker (README section 7)")
    p.add_argument("role", choices=["master", "worker", "off"],
                   help="master / worker; 'off' stops it and returns to single-machine mode")
    p.add_argument("--master", default="master", help="name of the master VM (default: master)")
    p.add_argument("--worker-cores", default=DEFAULTS["worker_cores"], help="Spark cores of this worker VM (default 2)")
    p.add_argument("--worker-spark-mem", default=DEFAULTS["worker_spark_mem"], help="Spark memory of this worker VM (default 1g)")
    p.set_defaults(fn=cmd_cloud)

    a = ap.parse_args()
    try:
        a.fn(a)
    except KeyboardInterrupt:
        say("\nStopped by user.")
        sys.exit(130)


if __name__ == "__main__":
    main()
