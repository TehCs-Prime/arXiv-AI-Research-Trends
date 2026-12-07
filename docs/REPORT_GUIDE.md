# Report guide: where to find everything

For the teammates writing the report and recording the video. You do not need to run anything:
every number, chart and screenshot is already in the repo. This page says which file answers which
part of the report.

## The project in 5 sentences

We built an **AI research trend map from arXiv**: which AI topics rise and fall, which terms are new,
and who works with whom, computed from all **3,283,256 arXiv papers** (5.8 GB, Kaggle version 315).
The computing runs on an **Apache Spark cluster with HDFS storage**, packed in Docker containers: one
master plus worker machines. We ran it two ways: on **one laptop** (workers = containers sharing one
computer) and on **three Azure cloud VMs** (workers = separate computers on a network). A **serial
version** (same code, one CPU) proves Spark gives exactly the same answers (`verify`) and is the
baseline for speed. Main finding: Spark helps a lot for heavy computation and large data, little or
not at all for light jobs, and **separate machines scale better than containers on one machine**.

**All final numbers on one page: `docs/RESULTS_SUMMARY.md`.**

## Where each report part comes from

| Report part | Read this | Pictures / tables |
|---|---|---|
| **Installation process** | DEVLOG entries tagged `INSTALL` (6 Dec: versions, Docker Desktop, image build; 7 Dec: Azure VMs). README sections 2 and 7 are the step-by-step version. | Screenshots 01, 02, 03, 05; logs `docs/logs/2026-12-06-image-build.txt`, `-cluster-start.txt`, `-spark-example.txt` |
| **Division of tasks** | DEVLOG "Change of roles" (6 Dec, `TASKS`); `docs/DEV_PLAN.md` "Who does what" | |
| **Deployment environment** (machines, containers, config) | DEVLOG `DEPLOY` entries; "Multi-machine cluster on Azure VMs" (7 Dec) has the VM table; "Laptop memory limit" (7 Dec) has the laptop limits. Architecture drawings: top of README and README section 7. | Screenshots 02, 03, 04a, 04b, 21 |
| **Data source and preprocessing** | DEVLOG `DATA` entries; `data/SOURCE.md` text is in the DEVLOG "Dataset source and download" | |
| **Algorithm / code** (MapReduce: map, flatMap, reduceByKey) | DEVLOG `ALGO` entries ("Part B/C", "Job 3", "Topic list refined"); code: `jobs/topics_spark.py`, `jobs/coauthor_spark.py`, `jobs/terms_spark.py`, shared logic `jobs/logic.py`, serial baseline `jobs/serial.py` | Screenshots 06a, 06b, 07 (Spark stages and executors) |
| **Correctness** | DEVLOG "Overnight laptop run" (laptop verify) and "Azure verify on the full data: PASS"; `results/full/verify.txt` | Screenshots 08, 08b |
| **Results: research findings** | DEVLOG "Overnight laptop run" → "Results made tonight" | `results/charts/full/` (see list below); screenshots 23, 23b, 24 |
| **Results: performance** | DEVLOG "Benchmark A results (laptop...)", "Benchmark B results (laptop...)", "Azure Benchmark A results ...", "Azure Benchmark B results ..." | `results/charts/benchmark/` (list below); screenshots 20, 22, 22b, 22c; table `results/charts/benchmark/bench_summary.md` |
| **Discussion: findings** | Every DEVLOG entry tagged `FINDING`; the "What the numbers show" bullets in the benchmark entries are written for the discussion | `bench_compare_scaling_full.png` |
| **Discussion: challenges** | Every DEVLOG entry tagged `CHALLENGE` (each has Problem / Cause / Fix). Good ones: Java/Hadoop/Spark version choice, data locality on the laptop (ANY → NODE_LOCAL, 6 Dec) and on Azure (a name mismatch, shown harmless with the DataNode read counters, 7 Dec), laptop memory limit, Azure student quota | Screenshots 10-error-locality-any, 10-error-locality-fixed; `results/dev/` is not in git, the memory numbers are in the DEVLOG |

## Charts to use

Research results (`results/charts/full/`, from the full data):

| File | Shows |
|---|---|
| `topics_heatmap.png` | Share of AI papers per topic per year, 2012–2026 (the main trend picture) |
| `topics_rising.png` / `topics_falling.png` | The biggest risers (LLMs, transformers, diffusion...) and fallers (CNNs, GANs, RNNs...) |
| `topics_small_multiples.png` | One small chart per topic |
| `topics_ai_papers_per_year.png` | How many AI papers per year (context for the shares) |
| `coauthor_top_pairs.png` | Strongest author pairs |
| `coauthor_most_connected.png` | Authors with the most repeat collaborators |
| `coauthor_communities.png` | Research communities (groups of authors who work together) |
| `coauthor_graph.gexf` | The network file, opens in Gephi if you want an interactive picture |
| `terms_rising.png` / `terms_falling.png` | Words and phrases rising or falling |
| `terms_brand_new.md` | Terms that did not exist before 2022 (chain of thought, gaussian splatting...) |
| `*.md` tables | Same numbers as text: paste into the report |

Performance (`results/charts/benchmark/`):

| File | Shows |
|---|---|
| `laptop-i7-13700HX_full/bench_runtime.png` | Laptop: time vs number of workers, with the serial time as dashed lines |
| `laptop-i7-13700HX_full/bench_speedup.png`, `bench_efficiency.png` | Laptop: speedup and efficiency vs 1 worker |
| `laptop-i7-13700HX/bench_datasize.png` | Laptop: time vs data size; where serial and Spark cross |
| `azure-2vm_full/...`, `azure-2vm/bench_datasize.png` | The same charts for the Azure cluster |
| **`compare/bench_compare_scaling_full.png`** | **Laptop vs Azure scaling side by side: the key finding** |
| `bench_summary.md` | Every median time and speedup as a table |

## Numbers you will need

| | Laptop | Azure |
|---|---|---|
| Machines | 1 laptop: Intel i7-13700HX (16 cores / 24 threads), 16 GB RAM, Windows 11, Docker Desktop (WSL 2, 10 GB) | 3 VMs, Southeast Asia: master Standard_D2s_v3 (Xeon E5-2673 v4), 2 workers Standard_D2s_v4 (Xeon Platinum 8272CL), each 2 vCPUs / 8 GB, Ubuntu 24.04 |
| Workers | containers, 2 CPUs + 2.5 GB each, 1–3 | separate VMs, 2 vCPUs + 8 GB each, 1–2 |
| Software | Java 17, Hadoop 3.5.0 (HDFS), Spark 4.1.4, Python 3.12 | same Docker image |
| Data | 3,283,256 papers, 5.8 GB, HDFS blocks of 32 MB (173 blocks), every block on every worker | same |
| Repeats | every measurement 3 times, median reported | same |

## Things to say carefully

- The laptop is faster in seconds (newer, faster cores, about 3x per core). The cloud scales better
  (adding a machine gives more of a speedup). Do not say "Azure was faster".
- The laptop used at most 3 workers because of memory (16 GB), Azure at most 2 because of the student
  quota (6 vCPUs). Both limits are real-world findings, not mistakes.
- The Azure master has an older CPU than the workers, so the Azure serial times are a little slow;
  the laptop serial times are the clean single-computer reference.
- The overnight laptop timings of 6–7 Dec (in "Overnight laptop run") were slowed by low memory.
  Use the 7 Dec benchmark tables, not those.

## Before putting screenshots in the report

The screenshots in `docs/screenshots/` are full-screen captures. Crop them to the useful part:
remove the browser's tab and bookmark bars and the Windows taskbar at the bottom, so only the
terminal output or the web page (Spark, HDFS, charts) is left.
