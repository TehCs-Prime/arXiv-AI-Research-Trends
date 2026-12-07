# Final results summary (7 Dec 2026)

All numbers come from `results/benchmark.csv` (laptop) and `results/benchmark-azure.csv` (Azure):
total seconds per run, **median of 3 runs**. The charts and `results/charts/benchmark/bench_summary.md`
use the time inside the job (without the 1–5 s to start each run), so they are slightly lower; the
conclusions are the same. Details and the story behind each run: `docs/DEVLOG.md` (7 Dec entries).

| Setup | Machines | Workers |
|---|---|---|
| **Laptop** | 1 laptop: i7-13700HX (16 cores / 24 threads), 16 GB RAM, Windows 11, Docker (WSL 2, 10 GB) | containers, 2 CPUs + 2.5 GB each, 1–3 |
| **Azure** | 3 VMs, Southeast Asia: master D2s_v3 (Xeon E5-2673 v4), workers D2s_v4 (Xeon Platinum 8272CL), 2 vCPUs + 8 GB each | separate VMs, 1–2 |

Data: arXiv metadata, Kaggle version 315: 3,283,256 papers, 5.8 GB (plus 10/25/50% samples).

## 1. Correctness: Spark output == serial output

| Job | Rows | Laptop | Azure |
|---|---|---|---|
| topics | 3,771 | IDENTICAL | IDENTICAL |
| coauthor | 5,116,773 | IDENTICAL | IDENTICAL |
| terms | 3,012,984 | IDENTICAL | IDENTICAL |

## 2. Full data: time (s)

| Job | Setup | Serial (1 CPU) | 1 worker | 2 workers | 3 workers |
|---|---|---|---|---|---|
| topics | Laptop | 244.9 | 163.0 | 103.5 | **80.6** |
| topics | Azure | 693.4 | 525.7 | **273.0** | – |
| coauthor | Laptop | **33.6** | 64.2 | 48.1 | 42.8 |
| coauthor | Azure | **104.5** | 193.6 | 124.0 | – |
| terms | Laptop | 119.5 | 166.6 | 118.8 | **103.5** |
| terms | Azure | 393.0 | 541.9 | **318.9** | – |

Spark speedup vs serial (most workers each setup had):

| Job | Laptop (3 workers) | Azure (2 worker VMs) |
|---|---|---|
| topics | 3.04x faster | 2.54x faster |
| coauthor | 0.78x (slower) | 0.84x (slower) |
| terms | 1.16x faster | 1.23x faster |

## 3. Scaling from 1 to 2 workers (key finding; perfect = 2.00x)

| Job | Azure (2 separate machines) | Laptop (2 containers on 1 machine) |
|---|---|---|
| topics | **1.93x** | 1.57x |
| coauthor | **1.56x** | 1.33x |
| terms | **1.70x** | 1.40x |

Laptop 1 → 3 workers: topics 2.02x, coauthor 1.50x, terms 1.61x (perfect = 3.00x).
Chart: `results/charts/benchmark/compare/bench_compare_scaling_full.png`. The chart uses job time, so
its labels are 0.01–0.02 higher (Azure 1.94 / 1.58 / 1.71, laptop 1.58 / 1.35 / 1.41; laptop at 3
workers 2.04 / 1.51 / 1.62).

## 4. Data size: Spark speedup vs serial (laptop 3 workers / Azure 2 workers)

| Data | Size | topics | coauthor | terms |
|---|---|---|---|---|
| 10% | 577 MB | 1.57x / 1.76x | 0.30x / 0.40x | 0.73x / 0.87x |
| 25% | 1.4 GB | 2.41x / 2.20x | 0.46x / 0.57x | 0.99x / 1.06x |
| 50% | 2.9 GB | 2.73x / 2.42x | 0.66x / 0.73x | 1.11x / 1.17x |
| full | 5.8 GB | 3.04x / 2.54x | 0.78x / 0.84x | 1.16x / 1.23x |

Charts: `results/charts/benchmark/laptop-i7-13700HX/bench_datasize.png`, `.../azure-2vm/bench_datasize.png`.

## 5. What it means

1. **topics** (heavy CPU work: keyword matching on every paper) gets 2.5–3x faster with Spark.
2. **coauthor** (light work, 5.1 million result rows) is slower with Spark: starting the job,
   shuffling the pairs between workers and collecting them on one driver costs more than the
   parallel work saves.
3. **terms** gains only a little: the final collect step runs on one machine and caps the speedup
   (Amdahl's law).
4. **Bigger data favours Spark** on both setups: its fixed overhead becomes a smaller share. terms
   changes from slower to faster at about 0.7–1.4 GB (depending on whether start-up time is counted).
5. **Separate machines scale better than one machine**: each Azure worker brings its own CPU, memory
   and disk; on the laptop the workers compete for the same ones (and Windows had to page memory).
   The laptop is still faster in seconds because each of its cores is about 3x faster.

## 6. Limits to mention

- Laptop: at most 3 workers (16 GB RAM; with 4, Windows swapped memory to disk).
- Azure: at most 2 worker VMs (student quota of 6 vCPUs; a quota increase was refused).
- The Azure master's CPU is older than the workers', so Azure serial times are a little slow.
- The Azure benchmark runs show data locality "ANY" for the input stage (a host-name mismatch, fixed
  afterwards). The DataNode counters show 0 remote reads, so all data was read locally and the times
  are valid (DEVLOG "Data locality on Azure").
