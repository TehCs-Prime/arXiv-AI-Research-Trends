# DEVLOG: build notes for the report

Append new entries at the bottom. Tag each entry with a report section:
`INSTALL` · `TASKS` · `ALGO` · `DEPLOY` · `DATA` · `OUTPUT` · `FINDING` · `CHALLENGE`

Entry format:

```
## YYYY-MM-DD: <short title>
- Did:
- Commands:
- Problem:
- Cause/fix:
- Decision:
- Report section:
- Screenshot:
```

---

## Design decisions so far (from planning)

- Problem: AI research trend map from arXiv (rising/falling topics + co-authorship). `ALGO`
- Stack: PySpark (RDD map → reduceByKey) on Spark Standalone + HDFS, in Docker Compose. Chosen over classic Hadoop MapReduce because Spark is now the industry standard and still follows the MapReduce model; Ray considered but targets GPU/unstructured AI workloads, so left for future work. `INSTALL` `ALGO`
- Topology: dedicated master (NameNode + Spark Master) + 1–4 workers (DataNode + Spark Worker). Master does no computation so speedup comes only from added workers. HA not used (out of scope, extra overhead). `DEPLOY`
- Two jobs: topic counts per month (+ monthly AI total for % share), co-author pair counts. Third "author activity" job dropped: mostly a copy of Job 1. `ALGO`
- Papers with > 30 authors skipped in the co-author job (one 1,000-author paper alone gives ~500k pairs). `ALGO` `DATA`
- No affiliation field in arXiv metadata, so "research groups" = author communities in the co-authorship graph. `DATA`
- Serial Python baseline on 1 CPU = single-computer reference and correctness check. `ALGO` `FINDING`
- Team split: code owner builds Parts A–F; teammates run benchmarks, write the report, record the video. `TASKS`

---

## 2026-12-06: Version choice (Java / Hadoop / Spark)
- Did: Checked official docs and the Apache download site for current releases and their Java support before pinning versions.
- Commands: checked https://dlcdn.apache.org/spark/ and /hadoop/common/; read the "runs on Java ..." line of each Spark docs page and the Hadoop 3.5.0 docs index.
- Problem: Spark 4.x dropped Java 8/11 (Java 17 is the minimum). The Hadoop 3.3/3.4 line officially supports Java 8 and 11 only (Java 11 at runtime only). So Spark 4 + Hadoop 3.4 in one image would mean running Hadoop on a Java version it does not officially support.
- Cause/fix: Hadoop 3.5.0 is "the first Hadoop release with full support for Java 17"; on the server side it *requires* Java 17. Spark 4.1.4 "runs on Java 17/21, Scala 2.13, Python 3.10+". Java 17 is supported by both, so one shared image works and separate HDFS/Spark images are not needed.
- Decision: **Java 17 (Eclipse Temurin JRE, Ubuntu 24.04 "noble") + Hadoop 3.5.0 + Spark 4.1.4 (bin-hadoop3) + Python 3.12** (Ubuntu package).
  - Spark 4.1.4 rather than 4.3.0/4.2.1: 4.1 is on its 4th patch release, so it is more mature; 4.3.0 came out only in Oct 2026 and raises the Python minimum to 3.11. We don't need any 4.2/4.3 feature, since we use the RDD API.
  - Spark 3.5.x (Java 8/11/17) with Hadoop 3.4 was the fallback option. Rejected because the 3.5 line is near end of life and Hadoop 3.5 already solves the Java problem.
  - The Spark binary bundles its own Hadoop 3.x client jars. They talk to the Hadoop 3.5.0 NameNode over the same RPC protocol (same major version 3).
  - Apple Silicon: Hadoop publishes a separate `-aarch64` tarball, and the Dockerfile picks it automatically via `TARGETARCH`, so teammates on M-series Macs can build the same image.
- Report section: INSTALL
- Screenshot: -

## 2026-12-06: Docker image + compose cluster (Part A) written
- Did: Created `docker/Dockerfile` (one image for all nodes), `docker/entrypoint.sh` (role = master or worker), `docker/fetch-apache.sh` (download + SHA-512 check), `docker/conf/spark-defaults.conf`, `docker/conf/log4j2.properties`, `docker-compose.yml`, `docker/cluster-check.sh`, `.gitattributes`, `.gitignore`, `.dockerignore`.
- Decision (image):
  - Python libraries (pandas, matplotlib, networkx) come from Ubuntu apt packages, so pip isn't needed (Ubuntu 24.04 blocks system-wide pip installs).
  - `tini` runs as PID 1 so `docker stop` shuts the Java daemons down cleanly.
  - Downloads try the Apache CDN first, then the permanent archive (archive.apache.org), so the build still works after a newer release replaces ours on the CDN.
  - `.dockerignore` sends only `docker/` as build context, so the multi-GB `data/` folder is never copied into the build.
- Decision (topology/config):
  - master = HDFS NameNode + Spark Master. The driver of a submitted job also runs here (client mode), but all tasks (executors) run on the workers.
  - workerN = HDFS DataNode + Spark Worker.
  - Workers are 4 explicit services (`worker1..worker4`) instead of `--scale`, so they get stable hostnames (shown in the Spark UI) and their own named HDFS volume (`dn1..dn4`), and HDFS data survives `docker compose down`.
  - Hadoop XML files are generated at start-up from environment variables (MASTER_HOST, HDFS_REPLICATION), so the same image will work for the multi-machine setup.
- Config values (defaults, aimed at a 16 GB laptop):
  - each worker: `cpus: 2`, `mem_limit: 2560m`, Spark worker 2 cores / 1g for executors, DataNode heap 256m
  - master: 2 CPUs, 3g limit, NameNode heap 512m, driver 1g
  - HDFS replication 1 for now (open question: replication vs. changing the worker count between benchmark runs; to decide in Part D)
- Ports: 8080 Spark Master UI, 7077 Spark Master, 4040 job UI, 9870 HDFS NameNode UI, 9000 HDFS RPC.
- Report section: DEPLOY
- Screenshot: -

## 2026-12-06: Docker Desktop installed (Windows 11, WSL 2 backend)
- Did: Installed Docker Desktop 4.101.0 with winget. Program in `C:\Program Files\Docker`; Docker data (WSL disk with images and volumes) on `I:\DockerData`.
- Commands: `winget install --id Docker.DockerDesktop -e --override "install --quiet --accept-license --backend=wsl-2 --wsl-default-data-root=I:\DockerData"`
- Decision: WSL 2 backend (WSL 2 + Ubuntu were already set up on this PC; it's the recommended backend on Windows Home). The data root goes on the larger drive (I: has 816 GB free vs 161 GB on C:) because images, HDFS volumes and the multi-GB dataset grow there.
- Report section: INSTALL
- Screenshot: -

## 2026-12-06: Docker image built
- Did: Built `arxiv-trends:latest` (Java 17 + Hadoop 3.5.0 + Spark 4.1.4 + Python 3 with pandas/matplotlib/networkx).
- Commands: `docker compose build --progress=plain` (log: docs/logs/2026-12-06-image-build.txt)
- Result: built in 2.7 min on the first build. Checksums OK for `hadoop-3.5.0.tar.gz` and `spark-4.1.4-bin-hadoop3.tgz`. Image disk usage 3.61 GB (1.35 GB compressed content).
- Problem: the build log shows `SyntaxWarning: invalid octal escape sequence` from networkx's own test files, and PowerShell printed `NativeCommandError`.
- Cause/fix: both are harmless, nothing to fix. The warnings come from Ubuntu's networkx test files being compiled by a newer Python. PowerShell 5.1 labels anything a program writes to stderr as an "error", even when the exit code is 0 (the build exited 0).
- Environment: Docker Engine 29.10.1, Compose v5.8.1, WSL 2 VM sees 24 CPUs / 7.6 GB RAM (WSL default = half of host RAM).
- Report section: INSTALL
- Screenshot: docs/screenshots/01-image-build.png

## 2026-12-06: Cluster up: 1 master + 2 workers
- Did: Started the master and two workers. Compose created a private network (`arxiv-ai-research-trends_default`) and named volumes `namenode`, `dn1`, `dn2`. On its first start the master formatted HDFS (`Storage directory /data/hdfs/namenode has been successfully formatted`).
- Commands: `docker compose up -d master worker1 worker2`, `docker ps`, `docker compose logs`, `docker compose exec master hdfs dfsadmin -report` (log: docs/logs/2026-12-06-cluster-start.txt)
- Result:
  - Spark Master `ALIVE` at spark://master:7077, with 2 workers registered (`Registering worker 172.18.0.x with 2 cores, 1024.0 MiB RAM`)
  - HDFS: `Live datanodes (2)`: worker1 and worker2
- Problem: worker logs show `Connection refused: master/172.18.0.2:7077` and `Retrying connect to server: master/172.18.0.2:9000` during the first seconds.
- Cause/fix: a start-up race. `depends_on` only waits for the master *container* to start, not for the Spark Master / NameNode inside it to be listening. Both daemons retry by design (DataNode once a second, up to 10 tries; Spark Worker retried once). Both workers registered within about 10 s: DataNodes at 08:56:52, Spark Workers at 08:57:00 and 08:57:04. No fix needed; a compose healthcheck could remove the noise later.
- Note: HDFS "Configured Capacity" shows ~1 TB per DataNode. That is the maximum size of the WSL 2 virtual disk, not real free space on I:.
- Note: the Spark Master lists workers by their container IP (172.18.0.3/.4). Container IPs are only reachable inside Docker's network, so the Worker links in the UI don't open from the Windows browser. This is expected.
- Report section: DEPLOY, CHALLENGE
- Screenshot: docs/screenshots/02-docker-ps.png, docs/screenshots/03-spark-master-ui.png

## 2026-12-06: Spark example jobs pass on 1 master + 2 workers (Part A done)
- Did: Ran `docker/cluster-check.sh` inside the master. It prints versions, checks HDFS, then runs three of Spark's built-in examples.
- Commands: `docker compose exec master bash /opt/work/docker/cluster-check.sh` (log: docs/logs/2026-12-06-spark-example.txt)
- Result:
  - Versions confirmed: OpenJDK 17.0.21.1, Hadoop 3.5.0, Spark 4.1.4, Python 3.12.3
  - HDFS: 2 live DataNodes; `hdfs dfs -put` of a 12.8 KB test file to `/test/README.md` worked
  - SparkPi (Scala, 100 tasks): `Pi is roughly 3.1423883142388314`, 5.7 s wall time (3.0 s app time in the Master UI)
  - pi.py (PySpark, 20 tasks): `Pi is roughly 3.146480`, 7.6 s wall time (3.6 s app time). Proves Python executors run on the workers.
  - wordcount.py reading `hdfs://master:9000/test/README.md`: e.g. `the: 23`, `Spark: 15`, 8.7 s wall time (5.3 s app time). Proves Spark reads from HDFS; a mini map → reduceByKey.
  - Worker logs show `Asked to launch executor ... /0` on worker1 and `.../1` on worker2 for **every** app; the Master REST API (`/json`) shows all 3 apps FINISHED using 4 cores (2 workers × 2 cores). The work was really spread over both workers.
- Note: "wall time" includes JVM start-up and executor launch (~2–4 s fixed overhead per job). On tiny inputs this overhead is larger than the compute time, which is why speedup can only be measured meaningfully on large data. Worth repeating in the FINDING section.
- Problem: the console showed `System.Management.Automation.RemoteException` after each `time` output.
- Cause/fix: cosmetic. PowerShell 5.1 wraps each stderr line of a native program (here bash's `time` output) in an error record. I removed those lines from the saved log. Teammates won't see this once `run.py` (Python) runs the commands.
- Report section: INSTALL, DEPLOY, OUTPUT
- Screenshot: docs/screenshots/05-spark-example.png

## 2026-12-06: Session summary (Part A)
- Picked Java 17 + Hadoop 3.5.0 + Spark 4.1.4, so HDFS and Spark share one image. Hadoop 3.5 is the first release with full Java 17 support, which removes the Spark 4 / Hadoop 3.4 Java conflict.
- Installed Docker Desktop (program on C:, data on I:\DockerData). Built the image (2.7 min, 3.6 GB) and started 1 master + 2 workers with Docker Compose.
- Proved the install with Spark's SparkPi, pi.py and wordcount (reading from HDFS). Executors ran on both workers (4 cores).
- Deferred: screenshot 04 (HDFS UI) until real arXiv data is uploaded. Multi-machine compose file comes after the jobs, because final results will be run on separate PCs.
- Tags covered: INSTALL, DEPLOY, OUTPUT, CHALLENGE

## 2026-12-06: Part B/C: shared job logic, Spark jobs, serial baseline (tiny sample)
- Did: wrote `jobs/logic.py` (plain functions, no Spark), `jobs/topics_spark.py`, `jobs/coauthor_spark.py`, `jobs/serial.py`, `config/topics.json`, a hand-made 10-line fixture `tests/fixtures/tiny.jsonl` (generated by `tests/make_tiny_fixture.py`) and unit tests `tests/test_logic.py`.
- Commands: `python -m unittest discover -s tests -v` (5/5 OK); then, in the master container: `hdfs dfs -put tests/fixtures/tiny.jsonl /data/tiny.jsonl`, `spark-submit --py-files jobs/logic.py jobs/topics_spark.py --input hdfs://master:9000/data/tiny.jsonl ...`, the same for the coauthor job, `python3 jobs/serial.py --job topics|coauthor ...`, then `diff` of the sorted outputs (log: docs/logs/2026-12-06-tiny-spark-vs-serial.txt)
- Result: Spark output == serial output for both jobs (topics 11 rows, co-author 5 rows) and matches the hand-computed expected values. Times on this tiny input: Spark job ~3.3 s (5.4 s including start-up), serial 0.03 s. Spark loses on tiny data because of fixed task-scheduling and Python-worker start-up overhead (FINDING for the report).
- Decision (algorithm, Job 1):
  - AI paper = any category in {cs.AI, cs.LG, cs.CL, cs.CV, stat.ML}, so cross-listed papers count (e.g. "math.OC stat.ML").
  - Month = month of the FIRST version (`versions[0].created`), i.e. when the paper first appeared. `update_date` was rejected because it changes whenever metadata is edited.
  - Topic matching: title + abstract, lower-cased, hyphens turned into spaces, whitespace collapsed; whole-word match with an optional plural "s"/"es". So "Transformers" matches "transformer" but "transformation" doesn't, and "self supervised" == "self-supervised".
  - A paper counts at most once per topic. 20 topics with keywords in `config/topics.json` (editable without code changes); they include falling topics (SVM, Bayesian, RNN) as well as rising ones (LLM, diffusion, RAG), so the trend chart shows both directions.
  - Every AI paper also emits (`__all_ai__`, month), so % share = topic count / AI total that month.
  - Papers with no parsable date are skipped.
- Decision (algorithm, Job 2):
  - Only AI papers, to match the project theme and keep the graph about AI research groups.
  - Names come from `authors_parsed` ([last, first, suffix]) → "first last", accents removed (NFKD), lower-case, dots removed. So "Müller, J." == "Muller, J." and "E.L. Berger" == "E. L. Berger". A duplicate author inside one paper counts once.
  - Papers with < 2 or > 30 unique authors are skipped.
  - Pairs are sorted (A < B) so A–B and B–A are the same key.
- Decision (Spark design):
  - RDD chain `textFile → map(parse) → flatMap(keys) → map((k,1)) → reduceByKey(add)`, so the MapReduce model is visible.
  - The topics result is small, so it uses `collect()`. The co-author result can be millions of pairs, so it streams to the driver with `toLocalIterator()` (one partition at a time) instead of `collect()`, to avoid running the 1 GB driver out of memory. `--min-count` can cut the output size.
  - `logic.py` is shipped to the executors with `spark-submit --py-files`.
  - Each job prints `JOB_TIME_SECONDS` (read + compute + write) and `TOTAL_TIME_SECONDS` (+ Spark start-up) for run.py/bench to parse later.
- Decision (testing): Spark output is unordered, so the comparison sorts both files first. Dev test outputs go to `results/dev/` (gitignored).
- Problem: piping an inline bash script from PowerShell into `docker compose exec -T master bash` gave `bash: line 1: ﻿set: command not found` and `cat: 'results/dev/coauthor_spark.tsv'$'\r'`.
- Cause/fix: Windows PowerShell 5.1 adds a byte-order mark (BOM) at the start and a CRLF at the end when piping text to a program, so bash saw an invisible character before `set` and a `\r` on the last line. The jobs themselves were not affected. Lesson for run.py: call `docker compose exec` from Python with argument lists, never by piping text from PowerShell.
- Report section: ALGO, OUTPUT, FINDING, CHALLENGE
- Screenshot: -

## 2026-12-06: Dataset source and download
- Did: Downloaded the Kaggle "arXiv Dataset" (Cornell University) to `Assignment 2\data\arxiv.zip`, outside the repo. Source details are recorded in `data\SOURCE.md`.
- Source: https://www.kaggle.com/datasets/Cornell-University/arxiv. Licence CC0 (public domain). Kaggle version 315, last updated 2026-12-05. 1.91 GB zip, ~5.8 GB unzipped (`arxiv-metadata-oai-snapshot.json`, one JSON object per paper).
- Commands: `curl -L -o arxiv.zip https://www.kaggle.com/api/v1/datasets/download/Cornell-University/arxiv`
- Decision: public datasets can be downloaded anonymously, so no Kaggle account or `kaggle.json` API key is needed, which is easier for teammates and avoids handling a secret. The data stays outside the repo so the multi-GB file can never be committed. Compose mounts it read-only into the master at `/data/local` via `DATA_DIR` (set in the local `.env`; default `./data`).
- Report section: DATA
- Screenshot: -

## 2026-12-06: Real data: unzip, samples, HDFS load, first real-data run (1%)
- Did: Downloaded the zip and checked it: size matched exactly (1,914,064,983 B) and Python's `zipfile.testzip()` found no CRC errors. Unzipped `arxiv-metadata-oai-snapshot.json` (5,776,821,150 B) in 25 s.
- Data facts:
  - 3,283,256 papers.
  - Every record has `id, submitter, authors, title, comments, journal-ref, doi, report-no, categories, license, abstract, versions, update_date, authors_parsed`.
  - **The file is ordered by id, NOT by date** (the last line is a 1996 `supr-con` paper).
- Decision (sampling): wrote `tools/make_sample.py` (stdlib only). A paper is kept in the p% sample if `crc32(id) mod 10000 < p*100`. Taking the "first N lines" would be biased because of the id ordering. The hash sample is fair across years and categories, reproducible (teammates get identical samples) and nested (1% ⊂ 10% ⊂ ...). One pass over the full file took 9 s.
  - 1%: 32,463 papers, 56.8 MB
  - 10%: 327,970 papers, 576.8 MB
- Commands: `python tools/make_sample.py --input data/arxiv-metadata-oai-snapshot.json --percents 1 10`; `docker compose up -d master` (to add the new data mount); `hdfs dfsadmin -safemode wait`; `hdfs dfs -put /data/local/sample_XXpct.jsonl /data/`; `hdfs fsck ... -files -blocks -locations`
- Problem: `put: Cannot create file/data/sample_01pct.jsonl._COPYING_. Name node is in safe mode.`
- Cause/fix: after a restart, the NameNode stays in read-only "safe mode" until the DataNodes have reported their blocks. Fixed by running `hdfs dfsadmin -safemode wait` before writing; run.py must always do this before `load`.
- Result (HDFS layout, block size 128 MB, replication 1):
  - 1% sample = 1 block, on worker1 only.
  - 10% sample = 5 blocks: 3 on worker2, 2 on worker1.
  - Small files don't spread over the workers; files of several blocks do. This matters for data locality in benchmarks: the full file is ~44 blocks.
- Problem: uploading the 10% sample (577 MB) took 2 min 17 s (~4 MB/s).
- Cause/fix (suspected, to measure): the master reads the file through the Windows→Docker Desktop shared folder (`I:\...\data` → `/data/local`), a known slow path. At this rate the full 5.8 GB takes ~23 min to load. To investigate before writing `run.py load`.
- Result (1% real sample, 2 workers):
  - Spark == serial for both jobs: topics **IDENTICAL (1,542 rows)**, co-author **IDENTICAL (77,273 pairs)** (log: docs/logs/2026-12-06-sample01-spark-vs-serial.txt).
  - Times: topics Spark 4.89 s vs serial 8.29 s; co-author Spark 4.27 s vs serial 4.44 s.
  - Caveat: NOT a fair comparison yet. Spark read from HDFS, while serial read through the slow Windows shared folder, and Spark used 4 cores vs serial's 1. For `bench`, the serial run must read from a container-local copy and be limited to 1 CPU.
- Result (sanity of the counts, 1% sample):
  - 6,419 AI papers.
  - Top topics: LLM 996, transformers 627, RL 424, CNN 337.
  - Trends look right: LLM 0 papers in 2016/2020 → 192 in 2024 → 390 in 2026; transformers 0 in 2016 → 19 in 2020 → 134 in 2026; GAN and SVM flat or falling.
- Finding/limitation: common names collide. The top pairs include "michael backes | yang zhang" and "di wang | lijie hu"; arXiv has no author IDs, so different people with the same name are merged. Mention as a limitation in the report.
- Report section: DATA, DEPLOY, OUTPUT, CHALLENGE, FINDING
- Screenshot: docs/screenshots/04a-hdfs-datanodes.png, docs/screenshots/04b-hdfs-data.png

## 2026-12-06: Spark History Server added; jobs on the 10% sample (2 workers); verify passes
- Did: Added the Spark History Server on the master, so finished jobs stay viewable at http://localhost:18080. The live UI on port 4040 disappears when a job ends. Changes:
  - `spark-defaults.conf`: event logs now go to `/data/hdfs/spark-events` (the master's persistent volume).
  - `entrypoint.sh`: starts `org.apache.spark.deploy.history.HistoryServer`.
  - compose: publishes port 18080.
  - Rebuild and restart took seconds; HDFS data was kept in the volumes.
- Problem: right after the restart, `hdfs dfsadmin -safemode wait` failed with `Connection refused` (master:9000).
- Cause/fix: `safemode wait` only waits for safe mode to end. It does NOT retry while the NameNode process itself is still starting. run.py must first poll until the NameNode answers, then run `safemode wait`.
- Commands: `spark-submit --py-files jobs/logic.py jobs/topics_spark.py --input hdfs://master:9000/data/sample_10pct.jsonl ...` and the same for coauthor; the History Server REST API (`/api/v1/applications/<id>/allexecutors`, `/stages`); then serial on the same sample and a sorted diff (logs: docs/logs/2026-12-06-sample10-*.txt)
- Result (10% = 327,970 papers, 577 MB, 5 HDFS blocks, 2 workers × 2 cores):
  - Topics: 5 partitions, 2,672 rows, JOB 14.50 s (16.36 s total). Executors: worker1 4 tasks / 269 MB, worker2 6 tasks / 308 MB, driver (master) 0 tasks. 2 stages (map side `reduceByKey`, then `collect`). Shuffle write only **35 KB**: map-side combine adds counts on each worker before the shuffle.
  - Co-author: 715,136 pairs, JOB 12.88 s (14.27 s total). Shuffle write **13.2 MB**: most pairs are unique, so local combining saves little. `toLocalIterator` shows as 5 small result stages (one per partition); the map stage is not recomputed, because Spark reuses the shuffle files.
  - Verify: Spark == serial, **IDENTICAL** for topics (2,672 rows) and co-author (715,136 rows).
- Finding (important for bench design):
  - Serial topics took 85.5 s reading through the Windows shared folder (`/data/local`) but **21.0 s** reading a container-local copy; co-author took 40.1 s via the shared folder.
  - A bulk `cat` of the file over the shared folder takes only 7.2 s, so the slowness comes from Python's many small line-by-line reads through Docker Desktop's Windows↔Linux file bridge.
  - Fair 10% comparison: Spark 14.5 s (4 cores) vs serial 21.0 s (1 core) = **~1.45× speedup only**, for two reasons: (1) fixed scheduling and Python-worker start-up overhead on a small input, and (2) 5 partitions on 4 cores, which runs as 2 "waves" with the last task alone.
- Decision (for Part D, run.py):
  - (a) The serial baseline reads a container-local copy and is limited to 1 CPU.
  - (b) `load` copies data in bulk into the container first, then runs `hdfs dfs -put` (to test whether this also fixes the ~4 MB/s upload).
  - (c) The default partition count is ~3 × total worker cores, so tasks spread evenly.
  - (d) Wait for the NameNode port before `safemode wait`.
- Report section: DEPLOY, OUTPUT, FINDING, CHALLENGE
- Screenshot: docs/screenshots/06a-job-topics-stages.png, 06b-job-topics-executors.png, 07-job-coauthor-done.png

## 2026-12-06: Output preview on the 10% sample (sanity check before run.py)
- Did: Throwaway preview script (`results/dev/peek.py`, not committed), run inside the master with pandas/networkx/matplotlib. Log: docs/logs/2026-12-06-sample10-output-preview.txt. Chart: results/dev/sample_10pct/preview_topic_share.png
- Result (topics, % of AI papers mentioning each topic):
  - AI papers per year (10% sample) grew from 309 (2012) to 4,377 (2020) to 13,499 (2026).
  - Rising 2020→2026: LLM 0.0 → 28.4 %, vision-language 0.1 → 7.7 %, transformers 5.7 → 11.4 % (peak 14.1 % in 2024), diffusion 0 → 5.6 % (2024), RAG 0 → 2.3 %.
  - Falling: CNN peaked at 14 % in 2017, down to 2.3 % in 2026; RNN peaked at 8 % in 2016, down to 1.0 %; GAN peaked in 2019 at ~4 %, down to 0.5 %; SVM 4.1 % (2014) → 0.2 %; Bayesian 7.4 % (2014) → 2.2 %.
  - The peak years read like a history of deep learning (SVM/Bayesian → CNN/RNN → GAN → transformers → LLM/RAG/VLM), so the keyword approach works.
- Result (co-author): 715,136 pairs; 56,318 with ≥ 2 joint papers; 1,800 with ≥ 5. Top pair: 23 joint papers. 155,396 authors; the largest connected group holds 79 % of them (a typical "giant component").
- Problem (data quality): the "most co-authors" ranking is dominated by very common names (`yang liu` 1,020 distinct co-authors, `wei wang` 670, `wei zhang` 549). arXiv has no author IDs, so many different people with the same name merge into one node. The top PAIRS look plausible (repeat collaborators, e.g. maosong sun | zhiyuan liu, luc van gool | danda pani paudel).
- Note: the last month (2026-12) is partial because the dataset was updated 2026-12-05. Early years have small counts in the sample and are noisy; the full data will be smoother.
- Report section: OUTPUT, FINDING, DATA
- Screenshot: -

## 2026-12-06: Decisions for charts (Part E)
- Decision: the co-author network graph, communities and "most connected authors" use only **repeat collaborations (≥ 3 joint papers)**. Reason: arXiv has no author IDs, so common names (e.g. "yang liu" with 1,020 co-authors in the 10% sample) merge many people into one node. Two different same-name people rarely build up ≥ 3 papers with the same partner, so the filter removes most false links but keeps real groups. The job itself still counts ALL pairs; the filter is applied only for the charts. The name-ambiguity issue is stated as a limitation in the report.
- Decision: trend charts plot **2012–2025 as full years**; 2026 is shown separately and labelled "Jan–early Dec" because the snapshot is from 2026-12-05.
- Report section: ALGO, DATA
- Screenshot: -

## 2026-12-06: Job 3 (emerging terms) added; PySpark overhead, warm-up and data-locality findings
- Did:
  - Added Job 3, a data-driven "emerging terms" job (a large-scale WordCount). It is an unbiased check on Job 1, whose topics come from our own keyword list.
  - Files: `logic.terms_of/term_keys/write_term_counts`, `jobs/terms_spark.py`, `serial.py --job terms`, `config/stopwords.txt`, plus 3 new unit tests (8/8 pass).
- Decision (algorithm, Job 3):
  - AI papers only; year of the first version.
  - Text: title + abstract, lower-cased, hyphens turned into spaces, LaTeX `$...$` removed.
  - Tokens: `[a-z][a-z0-9]+`.
  - Terms: 2-word terms (both words not stop words) and 3-word terms (first and last word not stop words, so "chain of thought" and "mixture of experts" are kept).
  - Each term counted once per paper (document frequency).
  - `(__all_ai__, year)` totals are emitted so a share can be computed.
  - `--min-count 3` drops rare (term, year) rows.
  - Stop words: English function words plus academic filler ("propose", "method", "novel"…). "large", "state", "high", "key" and "set" were removed from my first draft of the list because they would kill "large language model" and "state space model".
- Result (10% sample): 212,883 rows (5.2 MB); Spark == serial **IDENTICAL**; shuffle write 97.3 MB (vs 35 KB for topics and 13 MB for co-author), so this is the heaviest workload of the three. Logs: docs/logs/2026-12-06-sample10-terms*.txt
- Result (what it finds):
  - Rising 2021→2025 (share of AI papers): "large language models" 0.2 % → 20.7 %, "fine tuning" 2.3 % → 8.0 %, "vision language" 0.2 % → 4.7 %.
  - Falling 2018→2025: "neural networks" 18.9 % → 7.3 %, "convolutional neural networks" 6.0 % → 1.1 %, "recurrent neural" 3.0 % → 0.3 %.
  - Brand-new terms (almost absent 2018–21): chain of thought, foundation models, retrieval augmented generation, gaussian splatting, reasoning models, supervised fine tuning, multimodal large language models.
  - Side finding: links to code ("https github com") grew from 1.9 % of AI papers (2018) to 13.1 % (2025), i.e. more open-source code sharing.
  - Note for Part E: overlapping n-grams ("large language" / "language models" / "large language models") and URL fragments need merging or filtering before charting.
- Finding (performance, 10% sample, 2 workers × 2 cores):
  - First run: Spark 20.8 s vs serial 12.2 s (container-local input).
  - The History Server shows 37 s of total task CPU time vs 12 s for serial, i.e. **~3× CPU overhead per record in PySpark**. Every record crosses JVM ↔ Python (pickling), and PySpark's Python-side combine in `reduceByKey` is slower than `collections.Counter`.
  - No memory or disk spills.
- Experiment (logs in docs/logs/2026-12-06-sample10-terms-experiment.txt):
  - "In-mapper combining" (one `Counter` per partition before `reduceByKey`) was SLOWER: 23–27 s vs 12–17 s at 5 partitions. Keys rarely repeat inside a partition, so there is little to combine and a big dictionary to build. Rejected (a useful negative result).
  - 12 vs 5 partitions: no gain at this size.
  - `collect` vs `toLocalIterator` vs prefetch: within ~1–2 s. The **first variant run in each SparkContext was always ~4–5 s slower** (cold Python workers, cold file cache), so the first experiment's apparent "collect is 5 s faster" was an ordering artefact.
  - Decision: keep `toLocalIterator` (memory-safe on full data) with `prefetchPartitions=True`.
  - Decision: `bench` must run every measurement in a fresh `spark-submit` and repeat it (≥ 3).
- Problem: every task ran with locality `ANY` (no data locality).
- Cause/fix (two parts):
  - (1) Spark workers registered by IP (172.18.0.x) while HDFS reports block hosts by hostname (worker1/2), so they never matched. Fixed in `entrypoint.sh` with `--host $(hostname)` (overridable with `WORKER_HOST`, needed for multi-machine).
  - (2) Forcing `minPartitions` produces input splits that straddle HDFS blocks, and for those Hadoop reports IPs instead of hostnames (seen with a `preferredLocations` probe). So jobs keep the default of one partition per 128 MB block, and the `--partitions` help text warns about this.
  - After the fix: all 5 tasks `NODE_LOCAL`; terms job 20.8 s → 17.4 s. Essential for the multi-machine runs, where non-local reads cross the real network.
- Report section: ALGO, OUTPUT, FINDING, CHALLENGE, DEPLOY
- Screenshot: -

## 2026-12-06: Topic list refined using Job 3's findings
- Did: Added 4 topics to `config/topics.json` (20 → 24 topics), because Job 3 (data-driven emerging terms) showed them rising sharply but our hand-made list had missed them:
  - "chain-of-thought and reasoning models": chain of thought, reasoning model, test-time scaling
  - "foundation models": foundation model
  - "gaussian splatting": gaussian splatting
  - "fine-tuning": fine-tuning, fine-tuned, fine-tune, parameter-efficient, lora
- Decision / report point: **the topic list was refined using Job 3's findings.** Job 1 depends on a keyword list we chose, which is a possible bias. Job 3 counts all 2-/3-word terms without any list, so it acts as an unbiased check: it confirmed the existing rising/falling topics (LLM, transformers, vision-language up; CNN, RNN, GAN down) and revealed topics missing from the list, which were then added. Methodology section: "keyword list validated and extended with a data-driven term analysis". All unit tests still pass.
- Report section: ALGO, FINDING
- Screenshot: -

## 2026-12-06: Part D: run.py (one-command control) built and tested
- Did: Wrote `run.py` (stdlib only; calls `docker compose` with argument lists, never through a shell, so it behaves the same on Windows/macOS/Linux and avoids the PowerShell BOM/quoting problems). Commands: `smoke, up, down [--wipe], status, download, sample, load, job, baseline, verify, bench, plots` (plots is a stub until Part E). Every worker count, CPU, RAM and Spark-core setting is a flag (`--workers`, `--worker-cpus`, `--worker-mem`, `--worker-cores`, `--worker-spark-mem`), with defaults for a 16 GB laptop.
- Decision (serial memory): measured on the 10% sample:
  - topics 2,956 keys / 13 MB; coauthor 715,136 keys / 132 MB; **terms 5,774,417 keys / 1.2 GB**.
  - Full data would need ~5–8 GB for terms in one dictionary.
  - `serial.py` therefore splits counting into K on-disk hash buckets (pass 1: write each key to bucket crc32(key) % K; pass 2: count one bucket at a time). K is chosen automatically: terms ≈ 1 bucket per 300 MB of input, coauthor 1 per 2 GB, topics always 1.
  - Checked: buckets 1 vs 7 give IDENTICAL output (1% sample).
  - Report point: one computer must fall back to disk when the data no longer fits in RAM; Spark spreads the counts across the workers' memory.
- Decision (data loading): `load` now does `docker cp` of the file into a container-local volume (`datasets`, mounted at /data/datasets in the master), then `hdfs dfs -put` from there.
  - The DATA_DIR bind mount of the Windows folder and the `.env` file were removed (slow path, and an extra setting for teammates).
  - 10% sample: 2 min 17 s before → **8 s** now (3 s copy + 5 s put), even with 3 replicas.
  - The same local copy is the serial baseline's input, so serial no longer reads through the slow shared folder.
- Decision (HDFS layout for benchmarks):
  - Block size 32 MB (`-D dfs.blocksize=32m`), so samples get enough tasks: 1% = 2 blocks, 10% = 18 blocks, full ≈ 173 blocks (with 128 MB the 10% sample had only 5 blocks for 4–8 cores).
  - Replication defaults to the number of running workers. Loading while all benchmark workers are up puts every block on every worker, so reads stay local whatever the worker count. Cost: disk = size × replication (full data × 4 ≈ 23 GB).
- Decision (changing the worker count): `up --workers N` removes containers above N and starts 1..N. HDFS settings make the NameNode notice stopped DataNodes fast: stale after 30 s, reads avoid stale nodes, dead after 60 s (default 10.5 min). `up` waits until the NameNode answers, safe mode is OFF, live DataNodes == N, and Spark alive workers == N.
- Decision (serial baseline service): compose service `serial` (profile `tools`, `cpus: 1`, 3 GB) runs `jobs/serial.py` on the same image and the same container-local copy, i.e. one computer, one core.
- Decision (bench): each run is a fresh `spark-submit` (or `docker compose run serial`); outputs go to container `/tmp` so writing through the Windows mount doesn't distort the timing. Rows are appended to `results/benchmark.csv`: timestamp, label, mode, job, dataset, dataset_mb, workers, cores_per_worker, total_cores, repeat, job_seconds, total_seconds. `--label` names the setup (e.g. laptop vs multi-PC); `--out` lets dev test runs go elsewhere.
- Results:
  - `python run.py smoke` PASSED first time in 1 min 29 s: 8/8 unit tests, build, 2 workers, tiny dataset loaded, topics/coauthor/terms IDENTICAL Spark vs serial. Log: docs/logs/2026-12-06-runpy-smoke.txt
  - `up --workers 3` + `load` of the 1% and 10% samples: HEALTHY, 2 and 18 blocks. Log: docs/logs/2026-12-06-runpy-up3-load.txt
  - `bench --workers 3 2 1 --repeats 1 --dataset sample_10pct --jobs topics terms` completed in 5 min 6 s; each scale-down waited ~45 s for HDFS to mark the stopped DataNode dead. Log: docs/logs/2026-12-06-runpy-bench-test.txt
    - topics: serial 24.3 s | Spark 1w 21.7 s, 2w 14.4 s, 3w 11.9 s (2.0× vs serial)
    - terms: serial 12.7 s | 1w 22.1 s, 2w 16.1 s, 3w 14.5 s (Spark still slower than serial at 10% size; PySpark per-record overhead)
- Problem: `TypeError: must be real number, not str` in bench's progress line.
- Cause/fix: my bug. The time was formatted to a string for the CSV before printing it with `%.2f`; changed to `%s`.
- Problem (environment): Docker (WSL 2) has only 7.6 GB RAM (half of the host's RAM by default). 3 workers ≈ 9.4 GB and 4 workers ≈ 11.7 GB under load. `run.py up` prints a warning. To decide: raise the WSL memory limit (`.wslconfig`) for 4-worker runs, or benchmark 1–3 workers on this laptop. Goes into the README hardware advice.
- Report section: DEPLOY, ALGO, FINDING, CHALLENGE, OUTPUT
- Screenshot: docs/screenshots/08-verify-pass.png (requested)

## 2026-12-06: WSL memory raised to 12 GB; 4 workers running
- Did: created `C:\Users\User\.wslconfig` with `[wsl2] memory=12GB` (the laptop has 15.7 GB RAM; the WSL default is half, so Docker saw 7.6 GB), then `wsl --shutdown`. Docker Desktop restarted its engine by itself: Docker now has 11.7 GB. It's a limit, not a reservation. To undo: delete the file and run `wsl --shutdown`.
- Problem: after `wsl --shutdown` the containers came back (`restart: unless-stopped`), but `run.py up --workers 4` timed out on "waiting for 4 Spark worker(s)". `curl localhost:8080` from Windows gave HTTP 000, while inside the master the Spark Master listed all workers.
- Cause/fix: Docker Desktop did not restore port forwarding from Windows into the restarted containers. Fixed with `docker compose up -d --force-recreate master` (Windows → 8080 HTTP 200 again). `run.py` now asks the Spark Master for its worker count from INSIDE the master container (`curl` via `docker compose exec`) instead of through a Windows port, so it no longer depends on port forwarding and will also work unchanged on the multi-machine setup.
- Measured (`docker stats` every 2 s during the terms job on the 10% sample, 4 workers / 8 cores, 18 partitions, JOB 16.5 s): peak memory master 1.00 GB, workers 0.85–0.99 GB each; 4.6 GB in total. `run.py`'s warning estimate changed to 2 GB + 2.2 GB per worker, so 4 workers fit in 12 GB.
- Did: wrote down the current build (versions, jobs, run.py commands, key facts) in my private development notes. The teammate version of the commands goes into README.md (Part F).
- Report section: INSTALL, DEPLOY, CHALLENGE
- Screenshot: -

## 2026-12-06: Part E charts (analysis/plots.py, `run.py plots`)
- Did: wrote `analysis/plots.py` (pandas + matplotlib + networkx, runs inside the image through the `serial` service, so it works without the cluster). `python run.py plots [--dataset NAME] [--bench CSV]` writes PNG charts + CSV/Markdown tables to `results/charts/<dataset>/` and `results/charts/benchmark/<label>_<dataset>/`.
- Charts (Job 1 topics): AI papers per year (2026 in a lighter colour, partial); heatmap of all 24 topics × 2012–2025, rows ordered by peak year (reads like a timeline of AI); rising and falling topics (max 4 lines each, direct end labels); small multiples of every topic (one panel per topic, own y-scale); `topics_trend_table` (share 2015/2020/2025, change, peak year, trend).
- Charts (Job 2 co-authors): top 20 pairs (all pairs); most connected authors and communities use pairs with >= 3 joint papers only; Louvain communities (seed 42) with the 6 largest drawn, members table, and `coauthor_graph.gexf` for Gephi. 10%: 10,569 authors, 12,753 repeat links, 2,051 communities.
- Charts (Job 3 terms): rising (2021 to 2025) and falling (2018 to 2025) terms as dumbbell charts; `terms_brand_new` table (0–2 papers in 2018–2021, common in 2025); GitHub-link share as a side finding.
- Charts (benchmark): run time vs workers with the serial baseline dashed, speedup vs 1 worker with the ideal line, parallel efficiency; median of the repeats with min–max bars; `bench_summary` table incl. speedup vs serial; run time vs data size when several datasets were benchmarked.
- Decision (chart design): light theme for print; a fixed 4-colour order (blue, orange, aqua, yellow) checked with a colour-blind validator (all checks pass; 3 colours are low contrast, so every line also has a direct text label); one-hue blue scale for the heatmap; never more than 4 coloured lines (24 topics → heatmap + small multiples instead of 24 colours); every chart has a table with exact numbers.
- Problem: raw top terms were fragments of one phrase ("language models", "large language", "models llms" are all "large language models (LLMs)"), plus singular/plural twins and URL pieces.
- Cause/fix: 2-/3-word n-grams overlap by design. The chart picker replaces a term by the longest term containing it that is used at least 70% as often, drops terms covered by or chained onto an already picked phrase with a similar share, ignores plural "s" when comparing, and skips URL words, "et al" and terms ending in their own acronym. The job output itself is unchanged (still identical to serial).
- Problem: first renders had overlapping titles (small multiples), stacked hub names (community graphs), a clipped label (benchmark) and an empty band under the heatmap. Fixed by wrapping titles, labelling max 4 well-separated hubs, adding headroom, and constrained layout. Every chart was rendered and checked by eye.
- Finding (10% sample): LLMs 0.2% → 20.7% of AI papers (2021 → 2025, term data); topics: LLM 28.9%, transformers peaked 2024 (14%), CNNs peaked 2017 (14%) → 3.4%, Bayesian methods 13% (2012) → 2.3%. Brand-new phrases in 2025 include "findings highlight", "findings underscore", "remains underexplored": a writing-style shift that appears with LLM-assisted writing (worth one line in the discussion, as an observation, not a claim).
- Commands: `python run.py plots --dataset sample_10pct --bench results/dev/bench-test.csv`
- Report section: OUTPUT
- Screenshot: docs/screenshots/09-first-charts.png

## 2026-12-06: Part F README + teammate-proofing of plots/smoke
- Did: wrote `README.md` for teammates: what the project is (cluster diagram, 3 jobs), hardware table, install steps for Windows (Docker Desktop/WSL 2, Python with PATH, Git, `.wslconfig` memory=12GB) and macOS (Docker memory slider, `python3`), `smoke`, download/sample/load, verify, two benchmark plans (workers 1–4 on full data; data size 10/25/50/100% on 4 workers), speedup/efficiency definitions, chart list, screenshot list (20–24), demo flow for the video, troubleshooting table, command reference, data source + AI definition.
- Did: `plots --bench` accepts several CSV files (one per teammate/setup); rows are combined, so non-programmers never merge CSVs by hand. Tested with 2 CSVs + 1 missing file.
- Problem: `plots` on the tiny test file crashed: `KeyError: 2025` (tiny data has no papers in most years).
- Cause/fix: the topic table only had the years present in the data. Years 2012–2026 are now always filled (0 where missing), shares divide safely, and each chart group runs in a guard: one group failing prints a WARNING and the others still run.
- Did: `smoke` has a 5th step, `plots` on the tiny file, so the first test also checks the chart tools on the teammate's machine. Smoke PASS, 2 min 3 s (image already built). Tiny charts are gitignored (`results/charts/tiny/`).
- Decision: time estimates in the README for full data are scaled from the 10% runs and marked as estimates; a teammate should start with `--repeats 1`.
- Open: multi-machine section (README §7) waits for the laptops-vs-cloud-VM decision.
- Report section: DEPLOY

## 2026-12-06: Multi-machine setup on cloud VMs (docker-compose.cloud.yml, `run.py cloud`)
- Decision: multi-machine runs use Azure VMs (1 VM "master" + 2–3 VMs "worker1.."), not teammates' laptops. Reasons: Docker Desktop on Windows/macOS puts containers behind a virtual network (Spark and HDFS need many ports reachable in both directions), and campus Wi-Fi usually isolates clients. Linux VMs in one Azure virtual network reach each other on all ports, and resolve each other's names through Azure's internal DNS.
- Did: `docker-compose.cloud.yml`: same image, `network_mode: host`, so the Spark worker and the DataNode register under the VM's hostname (locality works as on one machine); no CPU/RAM limits (a worker gets its whole VM); serial service on the master VM with 1 CPU.
- Did: `python3 run.py cloud master|worker|off` writes the VM's role to `.cloud-role` (gitignored); after that every run.py command on that VM uses the cloud compose file. Checks before starting: the master VM is named `master`, `master` resolves, and it does not resolve to 127.x (Ubuntu's 127.0.1.1 hosts line would make the Spark Master listen only on itself).
- Decision (bench on several VMs): worker VMs cannot be stopped from the master, so all stay joined and Spark is limited instead: `--conf spark.executor.cores=C --conf spark.cores.max=N*C` (C = cores per worker VM). That gives exactly one C-core executor on each of N workers.
- Test (local simulation, 3 workers, role=master with the normal compose file): 3/2/1 workers → 3/2/1 executors (worker1-3 / worker2-3 / worker3), 36 tasks all NODE_LOCAL each time; topics 10%: 12.3 / 14.6 / 21.4 s, same as the earlier bench that really stopped containers (11.9 / 14.4 / 21.7 s). So the two ways of "using N workers" measure the same thing.
- Not yet tested: the real Azure network (host networking + Azure DNS). Needs one dry run on Azure before hand-over.
- Did: README section 7: create VMs (name, region, Ubuntu 24.04, D2s_v5 not B-series, same virtual network, 64 GiB master disk), install Docker, `cloud master/worker`, open web UI ports to "My IP", run inside tmux, copy results back with scp, stop VMs / delete resource group to save credit, cloud troubleshooting.
- Report section: DEPLOY

## 2026-12-06: Change of roles: code owner also produces all results
- Decision: I run the full-data jobs and benchmarks myself (single machine on my laptop, multi-machine on Azure VMs from my Azure for Students account); teammates write the report and record the video. Reason: everything needed now runs from one person's PC/account, which avoids hand-over delays and teammate hardware/network differences.
- Changed: DEV_PLAN "Who does what" and open decisions, SCREENSHOTS full-run section.
- Report section: TASKS

## 2026-12-07: Overnight laptop run: full-data verify PASS, benchmark stopped by low memory
- Did: 25%/50% samples (820,368 / 1,640,963 papers, 14 s); up 4 workers; loaded full + 10/25/50% with replication 4 in 3 min (full = 173 blocks of 32 MB, HEALTHY); `verify --dataset full`; `plots --dataset full`.
- Result (verify full, 4 workers × 2 cores vs 1 CPU): topics 3,771 rows, Spark 68.7 s vs serial 262.4 s (3.8×); coauthor 5,116,773 rows, 77.1 s vs 78.4 s (1.0×); terms 3,012,984 rows, 104.0 s vs 153.7 s (1.5×). All IDENTICAL. Memory peaks: workers ≤ 1.99 of 2.5 GiB, master 2.62 of 3 GiB (0.67 GB program memory, rest file cache), 0 OOM kills.
- Problem: Benchmark A (`bench --workers 1 2 3 4 --repeats 3 --dataset full`) was stopped at 00:50 after 6 serial runs, together with the sleep blocker: both had been started as background jobs of the terminal tool I was using, which stops its background jobs when Windows is critically low on memory (2.3 of 15.7 GB free afterwards).
- Cause: WSL may use 12 GB, and Linux keeps the repeatedly read 5.8 GB dataset as file cache, which WSL returns to Windows only slowly; 12 GB + Windows + open apps > 16 GB. The partial serial times show it: topics 256.5 → 267.4 → 278.1 s (creeping up), coauthor 65.6 / 42.5 / 48.4 s (noisy), so they are not reused.
- Fix (proposed): `.wslconfig` `[experimental] autoMemoryReclaim=dropCache` (WSL 3.0.5 supports it), close other apps, run the bench in its own PowerShell window (not as a background job of another tool). Cluster stopped (data kept); partial CSV moved aside: `docs/logs/2026-12-07-overnight-bench-STOPPED-partial.csv`.
- Finding: on the full data Spark beats serial clearly only for the CPU-heavy topics job (regex over every abstract). Coauthor and terms produce millions of output rows that all go back through the driver to one file, which limits the speedup (a sequential part, as in Amdahl's law).
- Report section: CHALLENGE (memory), OUTPUT (full results), FINDING (speedup per job)

## 2026-12-07: Laptop memory limit: WSL tuning, memory tests, benchmark capped at 3 workers
- Did: added `[experimental] autoMemoryReclaim=dropCache` to `C:\Users\User\.wslconfig` (WSL returns cached file memory to Windows when idle), then lowered `memory=12GB` to `10GB`; restarted the laptop; closed other apps (VS Code, Chrome, R, Webex). Ran a memory test twice: Spark terms + Spark coauthor + serial terms on the full data while `typeperf` logged Windows "Available MBytes" and "Pages Input/sec" every 5 s.
- Commands: `wsl --shutdown`; `python run.py up --workers 4`; `python run.py job terms --dataset full` (etc.); `typeperf "\Memory\Available MBytes" "\Memory\Pages Input/sec" -si 5 -o memtest.csv` (results: `docs/logs/2026-12-07-memtest1-12GB-4workers.csv`, `docs/logs/2026-12-07-memtest2-10GB-4workers.csv`; columns: time, available MB, pages read from disk per second)
- Problem: with 4 workers Windows swaps heavily. Test 1 (12 GB WSL, laptop up 3 days): available min 265 MB, paging avg 15,557 pages/s; Spark terms 152 s, coauthor 109 s, serial terms 179 s (overnight verify: 104 / 77 / 154 s). Test 2 (10 GB WSL, fresh restart): available min 154 MB, paging avg 10,576 (median 5,474) pages/s; 122 / 67 / 158 s.
- Cause/fix: Windows + background services (security software, HP Omen, svchost) need ~8 GB of the 15.7 GB; master + 4 workers need ~7-8 GB of real program memory at peak, so they do not fit together. Fix chosen: laptop benchmark uses at most 3 workers (1, 2, 3); the stopped 4th worker frees its memory. Bench runs in its own PowerShell window (`docs/logs/2026-12-07-run-bench-laptop.ps1`) so no other program's low-memory protection can stop it; memory logged for the whole run (`docs/logs/2026-12-07-bench-memory-laptop.csv`).
- Decision: one 16 GB machine runs out of memory before it runs out of CPU (24 threads). That is itself a finding: scaling up on one machine is memory-bound; spreading over several machines (Azure VMs) is the way past it.
- Report section: CHALLENGE, FINDING, DEPLOY

## 2026-12-07: Benchmark A results (laptop, full data, 1-3 workers)
- Did: `python run.py bench --workers 1 2 3 --repeats 3 --dataset full --label laptop-i7-13700HX`, run from its own PowerShell window (`docs/logs/2026-12-07-run-bench-laptop.ps1`), 12:14-13:23 (1 h 9 min), exit 0. Raw timings: `results/benchmark.csv`; console output: `docs/logs/2026-12-07-bench-A-workers-full.txt`; memory log: `docs/logs/2026-12-07-bench-memory-laptop.csv`.
- Setup: full dataset (3,283,256 papers, 5.8 GB, HDFS 173 blocks of 32 MB, every block on every worker); each worker 2 CPUs / 2.5 GB RAM / Spark 2 cores, 1 GB executor; serial baseline = 1-CPU container. Laptop i7-13700HX, 16 GB RAM, WSL limited to 10 GB, other apps closed.
- Results (total seconds, median of 3 runs; speedup = serial / Spark):

  | Job | Serial (1 CPU) | Spark 1 worker | 2 workers | 3 workers | Speedup at 3 workers |
  |---|---|---|---|---|---|
  | topics | 244.9 | 163.0 | 103.5 | 80.6 | 3.04x |
  | coauthor | 33.6 | 64.2 | 48.1 | 42.8 | 0.78x (slower) |
  | terms | 119.5 | 166.6 | 118.8 | 103.5 | 1.16x |

  Spark speedups vs serial: topics 1.50x / 2.36x / 3.04x; coauthor 0.52x / 0.70x / 0.78x; terms 0.72x / 1.01x / 1.16x (1 / 2 / 3 workers).
- Reliability: the 3 repeats of every setting are within ~5% (e.g. topics, 2 workers: 103.5 / 103.9 / 102.8 s). Windows paging during the run: median 737 pages/s (vs 5,474 in the 4-worker memory test), available memory min 235 MB / avg 1.3 GB. Some paging remains but no longer distorts the times.
- What the numbers show (for the report's discussion):
  - **topics scales well** (163 -> 103 -> 81 s): it is pure CPU work (keyword matching on every paper) and splits cleanly across workers; each extra worker still helps, with diminishing returns.
  - **coauthor is faster serially.** The computation is light, but it produces 5.1 million author pairs: Spark must shuffle them between workers, then the driver collects them into one output file. That fixed overhead (cluster start-up, task scheduling, shuffle, collect) costs more than parallel computing saves. Textbook case: distributed processing does not pay off for light jobs.
  - **terms gains only a little** (1.16x at 3 workers): its 3.0 million output rows go through the same shuffle-and-collect step on a single driver, so extra workers mostly wait. This is Amdahl's law: the serial part of a job limits its overall speedup.
  - **Serial runs got faster than last night** (coauthor 78 -> 34 s, terms 154 -> 120 s): evidence that the overnight `verify` timings were slowed by memory pressure, and that the memory fix (WSL 10 GB + reclaim, closed apps, 3 workers) worked.
- Report section: FINDING, OUTPUT

## 2026-12-07: Benchmark B results (laptop, data size 10/25/50%/full, 3 workers) + benchmark charts
- Did: `python run.py bench --workers 3 --repeats 3 --dataset sample_10pct sample_25pct sample_50pct --label laptop-i7-13700HX`, 13:23-13:53 (30 min), exit 0; the full-data point at 3 workers comes from Benchmark A. Console output: `docs/logs/2026-12-07-bench-B-datasize.txt`. Then `python run.py plots --dataset full`.
- Results (seconds, median of 3; speedup = serial / Spark with 3 workers = 6 cores):

  | Data | Size | topics serial / Spark | coauthor serial / Spark | terms serial / Spark |
  |---|---|---|---|---|
  | 10% | 577 MB | 24.1 / 15.3 (1.57x) | 2.8 / 9.2 (0.30x) | 11.7 / 16.0 (0.73x) |
  | 25% | 1,441 MB | 60.2 / 24.9 (2.41x) | 7.0 / 15.3 (0.46x) | 29.4 / 29.6 (0.99x) |
  | 50% | 2,883 MB | 118.9 / 43.6 (2.73x) | 15.8 / 24.0 (0.66x) | 58.7 / 53.0 (1.11x) |
  | full | 5,777 MB | 244.9 / 80.6 (3.04x) | 33.6 / 42.8 (0.78x) | 119.5 / 103.5 (1.16x) |

  (These use total_seconds. Charts and `results/charts/benchmark/bench_summary.md` use job_seconds, the time inside the job without container start-up, so they are 1-2 s lower; the conclusions are the same.)
- Findings (for the report's discussion):
  - **Spark's advantage grows with data size for every job.** Speedup rises 10% -> full: topics 1.57x -> 3.04x, coauthor 0.30x -> 0.78x, terms 0.73x -> 1.16x. Spark has a fixed overhead per job (start executors, schedule tasks, shuffle, collect to the driver); the bigger the data, the smaller that overhead is compared with the useful work.
  - **Break-even point:** for terms the serial and Spark lines cross at about 1.4 GB (25% sample): below that one computer wins, above it Spark wins (`bench_datasize.png`). topics wins at every size; coauthor never wins on this laptop (its work is too light for the overhead), but it is closing the gap as data grows.
  - Serial time grows linearly with data size (topics 24 -> 60 -> 119 -> 245 s: double the data, double the time), as expected for a single-core scan.
  - Scalability vs 1 worker (full data, `bench_speedup.png`): topics 2.04x at 3 workers (68% efficiency), terms 1.62x, coauthor 1.51x: below the ideal 3x because of the single-driver collect step (Amdahl's law).
- Evidence: Spark History Server report for all 54 benchmark apps, `docs/logs/2026-12-07-bench-history-executors-locality.txt` (`tools/history_report.py`): each app used exactly the intended executors (9 apps x 1, 9 x 2, 36 x 3), and all 11,988 tasks ran NODE_LOCAL (every block was read on the worker that stores it, no network reads).
- Problem: `bench_summary` showed `speedup_vs_1worker = 3.00` for the samples, and their speedup/efficiency charts had one invented point. Cause: the code assumed perfect scaling from the smallest worker count (time x workers) when no 1-worker run exists. Fix (analysis/plots.py): speedup vs 1 worker only when a 1-worker run exists (else blank), and no speedup/efficiency chart for a single worker count.
- Problem: `docker compose exec master python3 /opt/work/...` from Git Bash failed (`can't open file '/opt/work/C:/Program Files/Git/opt/work/...'`). Cause: Git Bash converts Linux-looking paths to Windows paths. Fix: `MSYS_NO_PATHCONV=1`. (run.py is not affected: it calls docker from Python.)
- Screenshot: docs/screenshots/22-speedup-chart.png, 22b-speedup-scalability.png, 22c-datasize-chart.png, 23-topic-trends.png, 23b-topics-rising.png, 24-coauthor-graph.png (copies of the chart files)
- Report section: OUTPUT, FINDING, CHALLENGE

## 2026-12-07: Multi-machine cluster on Azure VMs (master + 2 workers)
- Did: created 3 Ubuntu 24.04 VMs in one resource group `cst435`, region Southeast Asia, one virtual network `vnet-southeastasia-1` / subnet `snet-southeastasia-1` (172.16.0.0/24); installed Docker (get.docker.com, Docker 29.10.1, Compose 5.8.1); cloned the repo (commit a3c1ec7); `python3 run.py cloud master` on the master VM, `python3 run.py cloud worker` on each worker VM. `run.py status` on the master: "Spark alive workers : 2 (worker1, worker2) / HDFS live DataNodes : 2".
- Machines:

  | VM | Size | CPU (lscpu) | vCPUs / RAM | Disk | Private IP |
  |---|---|---|---|---|---|
  | master | Standard_D2s_v3 | Xeon E5-2673 v4 @ 2.3 GHz (Broadwell) | 2 / 8 GiB | 64 GiB Standard SSD | 172.16.0.4 |
  | worker1 | Standard_D2s_v4 | Xeon Platinum 8272CL @ 2.6 GHz (Cascade Lake) | 2 / 8 GiB | 30 GiB Standard SSD | 172.16.0.5 |
  | worker2 | Standard_D2s_v4 | Xeon Platinum 8272CL @ 2.6 GHz (Cascade Lake) | 2 / 8 GiB | 30 GiB Standard SSD | 172.16.0.6 |

- Problem: Azure for Students quota in Southeast Asia: Total Regional vCPUs 6; Standard DSv5 family 0 (the planned D2s_v5 not allowed); DSv3 and DSv4 families 4 each (= 2 VMs each). Requests to raise Total Regional to 8 and DSv4 to 8 (for a 3rd worker) were both rejected.
- Cause/fix: 6 vCPUs = 3 VMs of 2 vCPUs, so master + 2 workers. Because each family allows only 2 such VMs, the master is D2s_v3 and both workers D2s_v4 (identical workers keep the 1 -> 2 worker scaling fair). A first `worker2` attempt failed with `QuotaExceeded ... standardDSv3Family ... Current Limit: 4, Current Usage: 4` because worker1 had been created as D2s_v3 by mistake (the form kept the master's size); worker1 was resized to D2s_v4.
- Decision: B-series (burstable) VMs avoided although their quota is larger: they slow down once CPU credit runs out, which would distort timings. Note for the report: the serial baseline runs on the master VM, whose CPU (2016 Broadwell, 2.3 GHz) is older than the workers' (2019 Cascade Lake, 2.6 GHz), so the Azure serial time is somewhat pessimistic; the laptop serial baseline is the clean single-machine reference.
- Security: SSH (22) and the web UIs (8080, 9870, 18080, 4040) are open only to the owner's IP (NSG rules "My IP address"). Logins by a project-only SSH key (`~/.ssh/cst435_azure`, delete with the VMs). Auto-shutdown 23:00 (UTC+8) on every VM to save credit.
- Problem: starting `run.py cloud worker` over ssh with `nohup ... &` hung the ssh session (the background process kept the session's input open). Fix: `setsid nohup ... < /dev/null &`.
- Data: downloaded on the master VM with the version pinned, `https://www.kaggle.com/api/v1/datasets/download/Cornell-University/arxiv?datasetVersionNumber=315` (99 s); zip size 1,914,064,983 bytes, identical to the laptop's, so both setups process exactly the same papers (and the hash samples pick the same papers).
- Report section: DEPLOY, INSTALL, CHALLENGE
- Screenshot: docs/screenshots/21-multi-machine-ui.png

## 2026-12-07: Azure verify on the full data: PASS
- Did: `python3 run.py verify --dataset full` on the master VM (2 worker VMs), 16:32-17:05 (UTC+8). Log copied later to `docs/logs/2026-12-07-azure-verify-full.txt`.
- Result: identical output, same row counts as the laptop:

  | Job | Rows | Spark (2 worker VMs) | Serial (master VM, 1 CPU) | Speedup |
  |---|---|---|---|---|
  | topics | 3,771 | 268.7 s | 701.6 s | 2.6x |
  | coauthor | 5,116,773 | 118.6 s | 106.7 s | 0.9x |
  | terms | 3,012,984 | 310.4 s | 400.1 s | 1.3x |

- Finding: same pattern as the laptop (topics gains most, coauthor nothing, terms a little), so it does not depend on the hardware. Each Azure core is ~3x slower than the laptop's (serial topics 702 s vs 245 s): the laptop's i7-13700HX (2023) boosts to ~5 GHz, the VMs use 2016-2019 Xeon cores at 2.3-2.6 GHz. The cloud's advantage is adding machines on demand, not faster single cores.
- Report section: OUTPUT, FINDING

## 2026-12-07: Azure Benchmark A results (full data, 1-2 worker VMs) + key finding
- Did: `python3 run.py bench --workers 1 2 --repeats 3 --dataset full --label azure-2vm` on the master VM, 17:05-19:46 (UTC+8), exit 0. For "1 worker" Spark is limited with `spark.cores.max=2` (one executor on one worker VM); both worker VMs stay on.
- Note: the VM's `results/benchmark.csv` also holds the laptop rows (the file was committed and cloned, and bench appends). Rows are told apart by the `label` column (`laptop-i7-13700HX` / `azure-2vm`); only the azure rows are copied back as `results/benchmark-azure.csv`.
- Results (total seconds, median of 3):

  | Job | Serial (master VM, 1 CPU) | Spark 1 worker VM | 2 worker VMs | Speedup vs serial (2 VMs) |
  |---|---|---|---|---|
  | topics | 693.4 | 525.7 | 273.0 | 2.54x |
  | coauthor | 104.5 | 193.6 | 124.0 | 0.84x |
  | terms | 393.0 | 541.9 | 318.9 | 1.23x |

  Repeats within 1% (topics, 2 VMs: 273.4 / 272.6 / 273.0 s): dedicated cloud cores are a very stable test bed (laptop: within ~5%).
- **Key finding: separate machines scale better than containers on one machine.** Speedup from 1 to 2 workers (ideal 2.00x):

  | Job | Azure (2 real machines) | Laptop (2 containers, 1 machine) |
  |---|---|---|
  | topics | 1.93x | 1.57x |
  | coauthor | 1.56x | 1.33x |
  | terms | 1.70x | 1.40x |

  Why: each Azure worker brings its own CPU, memory, memory bandwidth and disk; on the laptop every extra worker competes for the same memory, disk and cooling (and Windows had to page memory). The laptop is still faster in absolute seconds (each core ~3x faster), but the cloud scales better: adding machines keeps paying off, while a single machine runs out of shared resources. This is the core argument for distributed computing, now backed by measurements.
- Report section: OUTPUT, FINDING

## 2026-12-07: Azure Benchmark B results (data size 10/25/50%/full, 2 worker VMs)
- Did: `python3 run.py bench --workers 2 --repeats 3 --dataset sample_10pct sample_25pct sample_50pct --label azure-2vm`, 19:47-21:16 (UTC+8), exit 0; the full-data point comes from Azure Benchmark A. Logs copied to `docs/logs/2026-12-07-azure-*.txt` (data prep, verify, bench A, bench B, History Server evidence); Azure rows only in `results/benchmark-azure.csv` (81 rows); Azure verify in `results/full/verify-azure.txt`.
- Results (seconds, median of 3; serial on the master VM / Spark on 2 worker VMs, speedup):

  | Data | Size | topics | coauthor | terms |
  |---|---|---|---|---|
  | 10% | 577 MB | 70.0 / 39.9 (1.76x) | 9.4 / 23.6 (0.40x) | 37.9 / 43.5 (0.87x) |
  | 25% | 1,441 MB | 172.8 / 78.7 (2.20x) | 23.7 / 41.5 (0.57x) | 94.0 / 88.5 (1.06x) |
  | 50% | 2,883 MB | 347.6 / 143.6 (2.42x) | 51.0 / 69.8 (0.73x) | 190.3 / 163.1 (1.17x) |
  | full | 5,777 MB | 693.4 / 273.0 (2.54x) | 104.5 / 124.0 (0.84x) | 393.0 / 318.9 (1.23x) |

- Finding: the same trend as on the laptop: Spark's advantage grows with data size for every job, and terms breaks even at roughly 0.7-1.4 GB (Azure: about 0.7 GB by job time, the measure the charts use, or about 1.2 GB by total time including the ~5 s to start each run; laptop: about 1.3-1.4 GB). The exact point depends on the overhead counted; the trend is the same. The pattern does not depend on the hardware; it comes from Spark's fixed overhead per job (start-up, scheduling, shuffle, collect) becoming a smaller share as the data grows.
- Report section: OUTPUT, FINDING

## 2026-12-07: Data locality on Azure: label ANY, but every read was local; fixed
- Problem: the History Server report for the Azure runs showed the input stage (the one that reads the data from HDFS) with locality `ANY`, while all later stages were `NODE_LOCAL` (on the laptop everything was `NODE_LOCAL`).
- Cause: Spark's driver gets each block's location as an IP address and turns it into a name with a reverse DNS lookup. On Azure that gives `worker1.internal.cloudapp.net`, but the Spark workers had registered as `worker1`. Different names, so Spark could not match a block to the worker holding it. Checked with a small probe (`SparkContext.getPreferredLocs` → `worker1.internal.cloudapp.net, ...`, executors `worker1, worker2`). Making the HDFS DataNode register as `worker1` (`dfs.datanode.hostname`) did not help, because the driver uses the IP + DNS, not the HDFS name; that change was undone.
- Were the timings affected? No. Each DataNode counts where its reads come from (JMX `DataNodeActivity`): worker1 3,432 reads from local clients, 0 from remote; worker2 6,432 local, 0 remote. Every block was read on the machine that stores it (each worker holds a copy of every block, and HDFS always prefers the local copy). Spark also did not wait for a better location (it only waits when an executor on a preferred host exists). After the fix a test job on the 10% sample ran in 40.25 s vs 39.92 s before: no difference. So the benchmark numbers stand; only the label was wrong.
- Fix: `docker-compose.cloud.yml` sets `WORKER_HOST=reverse-dns`, and `docker/entrypoint.sh` then registers the Spark worker under the name DNS gives the VM's IP (`getent hosts <ip>`). After the fix the input stage on Azure is `NODE_LOCAL` (18/18 tasks). The laptop setup is unchanged (`smoke` passes, all tasks `NODE_LOCAL`). `run.py status` still shows the short names.
- Lesson: in a real network, every component must agree on one name per machine; a hostname that works on one machine (Docker's DNS on the laptop) may be different in the cloud.
- Report section: CHALLENGE, DEPLOY, FINDING

## 2026-12-07: Small fixes for the hand-over
- `run.py download` takes Kaggle version 315 by default (the one all results use), `--version latest` for the newest; `data/SOURCE.md` now records the version.
- `analysis/plots.py`: new chart `results/charts/benchmark/compare/bench_compare_scaling_full.png` (laptop vs Azure scaling side by side, the key finding); co-author communities and their member lists are now sorted with a name tie-break, so every run gives byte-identical tables (before, authors with equal counts could swap places between runs; the communities themselves never changed).
- README: 16 GB laptop = WSL 10 GB + 3 workers, real timings, Azure student quota (D2s_v3/v4), protect SSH, filter Azure rows, dataset version. `docs/REPORT_GUIDE.md` written for the report writers. DEV_PLAN definition of done ticked.
- Report section: DEPLOY

## 2026-12-07: Session summary
- Laptop: memory problem diagnosed and fixed (WSL 10 GB + reclaim, apps closed, 3 workers); full benchmarks done (1-3 workers, 4 data sizes).
- Azure: master + 2 worker VMs set up from the README; full verify PASS; full benchmarks done (1-2 worker VMs, 4 data sizes); data-locality naming problem found, shown harmless, fixed.
- Key result: separate machines scale better (1 -> 2 workers: topics 1.93x on Azure vs 1.57x on the laptop), while the laptop is faster per core; Spark pays off for heavy jobs and big data, not for light jobs.
- Covered: CHALLENGE, FINDING, OUTPUT, DEPLOY, INSTALL.

## 2026-12-07: Final results on one page
- Did: wrote `docs/RESULTS_SUMMARY.md`: correctness (laptop + Azure), full-data times, speedups, 1 -> 2 worker scaling (Azure 1.93x / 1.56x / 1.70x vs laptop 1.57x / 1.33x / 1.40x for topics / coauthor / terms, total time), data-size speedups, what it means, limits. All values from `results/benchmark.csv` and `results/benchmark-azure.csv` (total seconds, median of 3); the charts use job time and are 0.01-0.02 higher for the scaling ratios. Linked from `docs/REPORT_GUIDE.md`.
- Report section: OUTPUT, FINDING
