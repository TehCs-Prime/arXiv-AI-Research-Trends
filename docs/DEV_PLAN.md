# DEV PLAN — my reference (code owner)

CST435 Assignment 2 · AI Research Trend Map from arXiv · Due **Thu 31 Dec 2026**

---

## The big picture

Our group needs to:

1. Take a huge file of AI research papers (Kaggle arXiv metadata, a few GB).
2. Use several computers working together (Spark on a cluster) to count things in it.
3. Show that several computers are faster than one.

**My job: write the programs.** My teammates run them, then write about the results.

> Think of it as building a kitchen so my teammates can cook without knowing how the kitchen was built.
> I build a "press-a-button" project folder. They press the buttons, get the charts and timings, and use them in the report and demo.

---

## Tech stack (and why, one line each)

| Layer | Tech | Why |
|---|---|---|
| Language | Python 3 | Main language of AI/data work |
| Processing | Apache Spark (PySpark), RDD `map` → `reduceByKey` | Industry standard; classic MapReduce is largely legacy. Still the MapReduce model |
| Cluster manager | Spark Standalone | Simple master–worker, no YARN needed |
| Storage | HDFS (Apache Hadoop) | All workers read the same data, also across machines; covers "install Hadoop" |
| Containers | Docker + Docker Compose | Same setup on a laptop or cloud VMs |
| Stretch goal | Kubernetes | Named in the brief; only if time allows |
| Charts | pandas, matplotlib, NetworkX | Standard Python data stack |
| Sync | GitHub team repo | Teammates pull and run |

Not chosen: **Ray** (best for GPU/unstructured AI workloads; ours is CPU counting on structured metadata) → future work.

---

## Cluster topology: dedicated master + N workers

```
                ┌───────────────────────────┐
                │          MASTER           │
                │  HDFS NameNode            │
                │  Spark Master             │
                └─────────────┬─────────────┘
      ┌──────────────┬────────┴─────┬──────────────┐
 ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐
 │Worker 1 │    │Worker 2 │    │Worker 3 │    │Worker 4 │
 │DataNode │    │DataNode │    │DataNode │    │DataNode │
 │SparkWkr │    │SparkWkr │    │SparkWkr │    │SparkWkr │
 └─────────┘    └─────────┘    └─────────┘    └─────────┘
```

Why: the master only manages, so each added worker adds the same CPU/RAM → fair speedup comparison. Standard layout, light enough for laptops. HA (standby NameNode) skipped: fault tolerance is out of scope.

Two deployments of the same topology:
1. **Single machine**: master + 1–4 worker containers on one laptop (each worker CPU-limited).
2. **Multiple machines**: master on one PC/VM, one worker per other PC/VM (covers "multiple computers on cloud").

---

## What I build: Parts A–F

### Part A: the "computers" (Docker + HDFS + Spark)
- Docker image(s) with Java, Hadoop (HDFS), Spark, Python + pandas/matplotlib/networkx.
- `docker-compose.yml`: 1 master + up to 4 workers, fixed CPU/RAM per worker.
- `docker-compose.multi.yml` (or equivalent): master on one machine, workers on others.
- One command starts 1, 2, 3 or 4 workers.

### Part B: the counting programs (MapReduce in PySpark)
- **Job 1, topic counter**: keep AI papers (cs.AI, cs.LG, cs.CL, cs.CV, stat.ML) → month (from first version date) → match topic keywords in title + abstract → count `(topic, month)`. Also count total AI papers per month (for % share).
  → "transformers: 50 papers in 2018, 5,000 in 2024".
- **Job 2, co-author counter**: clean author names → skip papers with > 30 authors → count every sorted author pair.
  → "Author A and Author B wrote 25 papers together".
- Topic keywords live in one editable file.

### Part C: the "one computer" version (serial baseline)
- Same logic, plain Python, one process, 1 CPU, no Spark.
- Gives the single-computer time **and** a correctness check (outputs must match Spark exactly).

### Part D: one easy control script, `run.py`
| Command | Does |
|---|---|
| `python run.py smoke` | Quick end-to-end test on the tiny sample. Run first |
| `python run.py up --workers 3` / `down` | Start / stop the cluster |
| `python run.py load --data ...` | Put data into HDFS |
| `python run.py job topics` / `job coauthor` | Run a job, save output to `results/` |
| `python run.py baseline` | Run the serial version |
| `python run.py verify` | Spark output == serial output? |
| `python run.py bench --workers 1 2 3 4 --repeats 3` | Full performance experiment, timings → `results/benchmark.csv` |
| `python run.py plots` | Make all charts |
| `python run.py sample --percent 10` | Make 1/10/25/50/75% subsets |

Host needs only Docker + Python 3 (stdlib). Works on Windows, Mac, Linux.

### Part E: the chart makers
- Topic trend lines (counts + % share) and a rising/falling table.
- Co-author: top pairs, most connected authors, communities, graph image (+ `.gexf` for Gephi).
- Benchmark: run time, speedup vs ideal, efficiency.

### Part F: instructions (`README.md`)
- Step-by-step for teammates (Windows/Mac), hardware advice, what to screenshot, demo flow, troubleshooting.

---

## Who does what

*Changed on 6 Dec: I also produce all the results; teammates write the report and video.*

| Me | Teammates |
|---|---|
| Write Parts A–F | Write the report |
| Test that it works (smoke + 1–10% real sample + verify) | Record the video |
| Full data: verify, `bench` on my laptop (single machine) and on Azure VMs (multi-machine) | |
| Charts, screenshots, DEVLOG | |
| Hand over results package + walkthrough | |

---

## Build order

1. Jobs (Part B), tested on a small sample, no cluster yet.
2. Serial baseline (Part C) + check outputs match.
3. Docker cluster (Part A): run Spark's example job first (proof of install → report screenshot).
4. Run jobs on the cluster.
5. `run.py` (Part D).
6. Charts (Part E).
7. README (Part F) → a teammate follows it while I watch → fix gaps.

## Definition of done (before hand-over)

- [x] `smoke` passes on my laptop from a fresh clone (6 Dec, 70 s)
- [x] Jobs run on the cluster with 1–4 workers (laptop: 1–3 workers on the full data; Azure: 1–2 worker VMs)
- [x] `verify` passes (Spark == serial): full data on the laptop (6–7 Dec) and on Azure (7 Dec)
- [x] `bench` done on the full data + 10/25/50% samples, laptop and Azure (7 Dec; owner ran all of it, see roles change 6 Dec)
- [x] `plots` produces all charts (trend charts from the full data, benchmark charts, combined laptop + Azure)
- [ ] ~~A teammate ran the README steps without my help~~ (not needed since 6 Dec: teammates only write the report; the README was followed step by step for the Azure run instead)
- [x] DEVLOG.md filled (all report tags covered), screenshots 01–24 captured (see SCREENSHOTS.md)

## Hand-over package

1. Code in the GitHub repo + README
2. `docs/DEVLOG.md` (install/dev story, problems, design decisions)
3. `docs/screenshots/`
4. 10–15 min walkthrough call

---

## Timeline (today: Sun 6 Dec)

| Dates | Me | Team |
|---|---|---|
| 7–9 Dec | Docker cluster up, Spark example runs | Install Docker, download dataset, start report §1–3 |
| 10–12 Dec | Jobs + baseline + verify | Plan multi-machine setup (laptops or cloud VMs) |
| 13–15 Dec | `run.py`, charts | |
| 16–17 Dec | README, teammate dry run, **hand-over** | |
| 18–22 Dec | Fix bugs they hit | Full benchmarks (single + multi-machine) |
| 23–28 Dec | Review code sections of report | Report + video |
| 29–30 Dec | Final check | **Submit** (1-day buffer) |

## Open decisions

- [x] Multi-machine: cloud VMs on Azure for Students (decided 6 Dec; README section 7, `run.py cloud`).
- [x] Who runs the full benchmarks: me, on my laptop (16 GB; 3 workers, memory-bound) and on Azure (master + 2 worker VMs) (decided 6 Dec, done 7 Dec).
- [ ] Optional extra: run Job 1 also as classic Hadoop MapReduce for a "MapReduce vs Spark" comparison
