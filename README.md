# AI Research Trend Map from arXiv

CST435 Assignment 2. Which AI topics are rising or falling, and who works with whom,
computed in parallel on a **Spark + HDFS cluster in Docker**, and compared with
**one computer (serial)** for speed.

You do **not** need to program. You install two things, then type `python run.py ...`
commands. Everything else (Java, Hadoop, Spark, the Python libraries) is inside Docker.

```
                 your computer (Docker)
 ┌─────────────────────────────────────────────────────────┐
 │  master:  HDFS NameNode + Spark Master + History Server │
 │     │  (stores no data blocks, runs no tasks)            │
 │     ├── worker1:  HDFS DataNode + Spark Worker (2 CPUs)  │
 │     ├── worker2:  HDFS DataNode + Spark Worker (2 CPUs)  │
 │     ├── worker3   ...                                   │
 │     └── worker4   ...                 (1 to 4 workers)   │
 │  serial: the same jobs in plain Python on 1 CPU          │
 └─────────────────────────────────────────────────────────┘
```

| Job | Question | MapReduce shape |
|---|---|---|
| `topics` | How many AI papers per month mention each of 24 topics (LLMs, CNNs, diffusion ...)? | `(topic, month) → 1`, sum |
| `coauthor` | Which pairs of authors write AI papers together, and how often? | `(author A, author B) → 1`, sum |
| `terms` | Which 2- and 3-word terms appear in AI papers each year (finds new topics without a keyword list)? | `(term, year) → 1`, sum |

`verify` proves the Spark answers are **identical** to the serial answers, so the speed comparison is fair.

---

## Contents

1. [What you need](#1-what-you-need)
2. [Install (once)](#2-install-once)
3. [First test: `smoke`](#3-first-test-smoke)
4. [Get the data](#4-get-the-data)
5. [Run the experiments](#5-run-the-experiments)
6. [Charts](#6-charts)
7. [Multiple computers (cloud VMs)](#7-multiple-computers)
8. [Screenshots for the report](#8-screenshots-for-the-report)
9. [Demo flow (video)](#9-demo-flow-video)
10. [Troubleshooting](#10-troubleshooting)
11. [All commands](#11-all-commands)
12. [Data source](#12-data-source)

---

## 1. What you need

| | Minimum | Recommended | Why |
|---|---|---|---|
| RAM | 8 GB → up to 2 workers | **16 GB → 3 workers** (4 only with 32 GB) | master ≈ 2 GB + about 2.2 GB per worker |
| CPU | 4 cores | 8+ cores (or threads) | each worker uses 2 CPUs; the serial run uses 1 |
| Free disk | 15 GB (samples only) | **45 GB** (full data) | dataset 5.8 GB + a copy inside Docker + HDFS copies (one per worker) |
| OS | Windows 10/11, macOS (Intel or Apple Silicon), Linux | | |

Close big programs (games, many browser tabs, video calls) while benchmarking: they steal CPU time
and make the timings noisy.

---

## 2. Install (once)

### Windows

1. **Docker Desktop**: <https://www.docker.com/products/docker-desktop/>. Keep the default
   *Use WSL 2* option. Restart when asked. Open Docker Desktop and wait until the bottom-left says
   **Engine running**.
   *Optional:* if drive C: is small, Docker Desktop → Settings → Resources → Advanced →
   *Disk image location* lets you put Docker's data on another drive.
2. **Python 3** (3.9 or newer): <https://www.python.org/downloads/>. On the first installer
   screen tick **Add python.exe to PATH**.
3. **Git**: <https://git-scm.com/download/win> (defaults are fine).
   (No Git? On GitHub press *Code → Download ZIP* and unzip it instead.)
4. **Give Docker enough memory (needed for 3 workers).** By default Docker on Windows may use only
   half of your RAM. Open Notepad, paste the text below, and save it as `C:\Users\<your name>\.wslconfig`
   (choose *Save as type: All files*, so it is not saved as `.wslconfig.txt`):

   ```ini
   [wsl2]
   memory=10GB

   [experimental]
   autoMemoryReclaim=dropCache
   ```

   Use `10GB` on a 16 GB laptop. Then, in PowerShell, run `wsl --shutdown` and restart Docker Desktop.
   `memory` is a limit, not a reservation: it does not use 10 GB all the time. `autoMemoryReclaim` makes
   Docker give memory it only used as file cache back to Windows. We first tried 12 GB: Windows and its
   background programs were then left too little memory and swapped to disk, which slowed the jobs by
   up to 45% and made the timings unreliable.

### macOS

1. **Docker Desktop**: <https://www.docker.com/products/docker-desktop/> (choose *Apple Silicon* or
   *Intel* to match your Mac). Open it and wait for **Engine running**.
2. **Docker memory**: Docker Desktop → Settings → Resources → Memory: set about **10 GB** on a
   16 GB Mac (6 GB on an 8 GB Mac → use at most 2 workers). Apply & restart.
3. **Python 3**: macOS may ask to install developer tools the first time you type `python3`:
   accept. Or install it from <https://www.python.org/downloads/>.
4. **Git** comes with the developer tools.

> On macOS and Linux type **`python3`** wherever this README says `python`.

### Get the code

Open **PowerShell** (Windows) or **Terminal** (Mac) and run:

```bash
git clone https://github.com/TehCs-Prime/arXiv-AI-Research-Trends.git
cd arXiv-AI-Research-Trends
```

Every command below is typed **inside this folder**.

---

## 3. First test: `smoke`

```bash
python run.py smoke
```

What it does, in 5 steps:

1. Runs the unit tests on your computer.
2. Builds the Docker image and starts the master + 2 workers. The **first time takes 5–10 minutes**
   because it downloads Java, Hadoop and Spark (about 1 GB). Later runs take seconds.
3. Loads a tiny test file into HDFS.
4. Runs all 3 jobs on Spark **and** serially, and compares the answers.
5. Makes the charts. The tiny file gives almost empty charts: this only tests the tools.

It should end with:

```
topics    IDENTICAL rows=11  ...
coauthor  IDENTICAL rows=5   ...
terms     IDENTICAL rows=5   ...
RESULT: PASS

SMOKE TEST PASSED: the cluster works on this computer.
```

While the cluster is up you can open these pages in your browser:

| Page | Address | Shows |
|---|---|---|
| Spark Master | <http://localhost:8080> | the alive workers, running and finished jobs |
| HDFS NameNode | <http://localhost:9870> | DataNodes (*Datanodes* tab) and files (*Utilities → Browse the file system*) |
| Spark History | <http://localhost:18080> | details of finished jobs: stages, tasks, which worker ran what |
| Running job | <http://localhost:4040> | only **while** a job runs |

Stop the cluster when you are done: `python run.py down` (your data is kept).

---

## 4. Get the data

### 4.1 Download (about 10–20 minutes, depends on your internet)

```bash
python run.py download
```

It downloads the Kaggle arXiv dataset (1.9 GB zip, **no Kaggle login needed**) and unzips it to
`data/arxiv-metadata-oai-snapshot.json` (5.8 GB, 3,283,256 papers). The `data/` folder is never
uploaded to GitHub. After it finishes you can delete `data/arxiv.zip` to save 1.9 GB.

Kaggle publishes a new version of this dataset every week. `download` takes **version 315**, the one
all our results use, so you get exactly the same papers (zip size 1,914,064,983 bytes). For the newest
data use `python run.py download --version latest` (then your numbers will differ slightly from ours).

### 4.2 Make smaller samples (about 2 minutes)

```bash
python run.py sample --data data/arxiv-metadata-oai-snapshot.json --percent 10 25 50
```

This writes `data/sample_10pct.jsonl`, `data/sample_25pct.jsonl`, `data/sample_50pct.jsonl`.
A paper is picked by a fixed rule on its arXiv ID, so **everyone gets exactly the same samples**,
and the 10% sample is inside the 25% sample, which is inside the 50% sample.

### 4.3 Load the data into the cluster

**Start the largest number of workers you will benchmark first**, then load. On a 16 GB laptop use
**3** (with 4, master + workers need more memory than Windows can spare; see 5.2):

```bash
python run.py up --workers 3
python run.py load --data data/arxiv-metadata-oai-snapshot.json data/sample_10pct.jsonl data/sample_25pct.jsonl data/sample_50pct.jsonl
python run.py status
```

`status` lists the loaded datasets. Their names are what you type after `--dataset`:
`full`, `sample_10pct`, `sample_25pct`, `sample_50pct`.

Why load with all workers running? HDFS cuts each file into 32 MB blocks and stores one copy of
every block on **every** running worker. Then, whatever number of workers you test later, each
worker reads its blocks from its own disk (Spark calls this *data locality*), and the timing
measures computing, not copying data over the network.

Loading the full file takes a few minutes, and uses about 6 GB plus 6 GB per worker of Docker disk space.

---

## 5. Run the experiments

### 5.1 Check correctness on a sample (about 3 minutes)

```bash
python run.py verify --dataset sample_10pct
```

All three jobs must say `IDENTICAL` and the last line `RESULT: PASS`. The result is also saved in
`results/sample_10pct/verify.txt`.

### 5.2 Benchmark: more workers → faster?

```bash
python run.py bench --workers 1 2 3 --repeats 3 --dataset full --label laptop-yourname
```

For each job this runs: the serial version (1 CPU) 3 times, then Spark with 3, 2 and 1 workers,
3 times each. It starts and stops workers by itself. Every run is appended to
`results/benchmark.csv`, so an interrupted bench loses nothing that already finished.

- **Time:** about **1 hour 10 minutes** for `full` on our laptop (i7-13700HX, 16 GB).
  Try `--repeats 1` first to see how long one round takes on your computer.
- **Memory decides how many workers.** On a 16 GB laptop use at most 3 workers; with 4, Windows
  swapped memory to disk and the times became unreliable. Use 4 only with 32 GB or more.
- **Keep the computer idle:** close the browser, VS Code, R and similar apps, and run the bench in its
  own terminal window that you leave open. Anything else running changes the timings.
- `--label` names your setup in the charts: use something like `laptop-ali` or `3-pcs`.
- Plug in your laptop charger and stop it from sleeping (Windows: Settings → System → Power).
- Write down your hardware for the report: CPU model, number of cores/threads, RAM, OS
  (Windows: Settings → System → About; Mac: Apple menu → About This Mac).

### 5.3 Benchmark: bigger data → does Spark win more?

```bash
python run.py bench --workers 3 --repeats 3 --dataset sample_10pct sample_25pct sample_50pct --label laptop-yourname
```

This times serial vs 3 workers on three smaller data sizes (about 30 minutes on our laptop). The full
size at 3 workers comes from 5.2 (same label), so the chart gets four sizes and shows where Spark
starts to beat one computer.

### 5.4 Results of one job (for the trend charts)

The trend charts use the job outputs. `verify` already makes them; for the full data run:

```bash
python run.py verify --dataset full
```

(roughly 30 minutes, estimate: it runs every job on Spark and serially). Outputs go to `results/full/`.

### What the numbers mean

| Measure | Formula | Ideal |
|---|---|---|
| Speedup vs 1 worker | time(1 worker) ÷ time(N workers) | N |
| Parallel efficiency | speedup ÷ N | 100% |
| Speedup vs serial | time(serial, 1 CPU) ÷ time(Spark, N workers) | > 1 means Spark is faster |

Do not expect the ideal. Spark has fixed start-up costs (starting executors, planning, sending
results back to the driver), and on one laptop the workers share memory bandwidth and disk. On small
data these costs can make Spark *slower* than plain Python: that is a real finding worth reporting.

---

## 6. Charts

```bash
python run.py plots
```

Charts (PNG) and tables (CSV + Markdown, with the exact numbers) go to `results/charts/`:

| Folder / file | Shows |
|---|---|
| `<dataset>/topics_heatmap.png` | all 24 topics × 2012–2025, darker = bigger share of AI papers |
| `<dataset>/topics_rising.png`, `topics_falling.png` | the 4 fastest rising / falling topics |
| `<dataset>/topics_small_multiples.png` | one small chart per topic |
| `<dataset>/topics_ai_papers_per_year.png` | AI papers per year (2026 is a partial year) |
| `<dataset>/coauthor_top_pairs.png`, `coauthor_most_connected.png` | strongest collaborations, most connected authors |
| `<dataset>/coauthor_communities.png` | the 6 largest research groups (Louvain community detection) |
| `<dataset>/coauthor_graph.gexf` | the whole network, open in [Gephi](https://gephi.org/) for an interactive graph |
| `<dataset>/terms_rising.png`, `terms_falling.png`, `terms_brand_new.csv` | terms found from the data itself |
| `benchmark/<label>_<dataset>/bench_runtime.png` | time vs workers, serial baseline dashed |
| `benchmark/<label>_<dataset>/bench_speedup.png`, `bench_efficiency.png` | scalability |
| `benchmark/<label>/bench_datasize.png` | time vs data size (after 5.3) |
| `benchmark/bench_summary.csv` | every timing, speedups, all setups |

By default the trend charts use the largest dataset in `results/`; choose one with
`python run.py plots --dataset sample_10pct`.

**Combining teammates' timings:** each person sends their `results/benchmark.csv`. Save them inside
the project's `results/` folder under different names, then:

```bash
python run.py plots --bench results/benchmark-ali.csv results/benchmark-siti.csv results/benchmark-3pcs.csv
```

All setups then appear in `results/charts/benchmark/` and in one `bench_summary.csv`.

---

## 7. Multiple computers

The cluster runs on separate **cloud virtual machines (VMs)** on Microsoft Azure: one VM is the
master and every other VM is one worker, all on one private network. The commands are the same
as on one computer. Only the start is different: each VM is told its role once.

```
   Azure virtual network (private, VMs reach each other by name)
 ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
 │ VM "master"  │◄──│ VM "worker1" │   │ VM "worker2" │ ...
 │ NameNode     │   │ DataNode     │   │ DataNode     │
 │ Spark Master │◄──│ Spark Worker │   │ Spark Worker │
 │ serial (1CPU)│   └──────────────┘   └──────────────┘
 └──────────────┘
      ▲ you connect with ssh, and to the web pages with your browser
```

Why VMs and not our laptops? Docker on Windows/macOS hides containers behind a virtual network,
and campus Wi-Fi usually blocks laptops from talking to each other. Linux VMs on one Azure network
have neither problem.

### 7.1 Create the VMs (Azure portal, about 20 minutes)

1. Sign in at <https://portal.azure.com> with your student account (**Azure for Students** gives free
   credit, no credit card).
2. **Check how many CPUs you may use.** Search the top bar for **Quotas** → *My quotas*, filters
   *Provider: Compute* and your region. Easiest: press **Download** (CSV) and look for rows whose limit
   is not 0. Two kinds of limit apply at the same time:
   - *Total Regional vCPUs*: all VMs together. Each VM below has 2 vCPUs, so master + 2 workers needs 6.
   - One limit per **VM family** (e.g. *Standard DSv4 Family vCPUs*). A size can only be used if its
     family's limit is above 0.

   What we found on **Azure for Students** (Southeast Asia, Dec 2026): Total Regional 6; DSv5 family 0
   (so D2s_v5 is not allowed); DSv3, DSv4, DASv4 and other older D families 4 each (= 2 VMs of 2 vCPUs
   per family). Requests for more were rejected. So we ran **master + 2 workers**: the master as
   **Standard_D2s_v3**, both workers as **Standard_D2s_v4** (two families, because one family fits only
   2 VMs; the two workers are identical, which is what matters for the scaling test).
3. Create the **master** VM: search **Virtual machines** → *Create* → *Azure virtual machine*.

   | Field | Value |
   |---|---|
   | Resource group | *Create new*: `cst435` |
   | Virtual machine name | **`master`** (exactly this: the others find it by this name) |
   | Region | one region near you, e.g. *Southeast Asia*. **Same region for every VM.** |
   | Image | **Ubuntu Server 24.04 LTS - x64 Gen2** |
   | Size | *See all sizes* → a *D*-series size with 2 vCPUs and 8 GiB whose family your quota allows, e.g. **Standard_D2s_v3** (ours). **Not B-series**: those slow down once their CPU credit runs out, which ruins the timings. |
   | Authentication | *Password*, username `azureuser`, a strong password |
   | Public inbound ports | *Allow selected ports*: **SSH (22)** |
   | *Disks* tab → OS disk size | **64 GiB** (the master holds the dataset twice) |
   | *Networking* tab → Virtual network | keep the new one it suggests, and note its name |

   *Review + create* → *Create*.
4. Create **`worker1`**, **`worker2`** (and more if your quota allows) the same way, except:
   - Virtual machine name: `worker1`, `worker2`, ...
   - Size: the same size for every worker (ours: **Standard_D2s_v4**). **Check the size again**: the form
     may keep the size of the VM you created before. A `QuotaExceeded ... Family Cores` error means
     that family is full; pick a size from another allowed family.
   - The OS disk can stay at the default size (30 GiB is enough).
   - *Networking* tab: choose the **same virtual network** as the master. This is the most important
     setting: VMs on different networks cannot find each other.

   If you can, use the same size for the master too, so that the serial run on the master uses the same
   kind of CPU as a worker. (Ours could not: the master's CPU is older, so our Azure serial times are
   a little slow. Write the CPU of each VM in the report: on the VM, `lscpu | grep "Model name"`.)
5. **Protect the VMs**: on each VM's page → *Networking* → *Network settings* → click the **SSH** rule →
   Source **My IP address** → Save. Then only your computer can even try to log in. Optional, to save
   credit: *Auto-shutdown* (left menu) → on, e.g. 23:00 your time zone.

### 7.2 Install Docker on each VM (5 minutes per VM)

On the VM's page, copy its **Public IP address**. In PowerShell (Windows) or Terminal (Mac):

```bash
ssh azureuser@<public IP>
```

Type `yes` the first time, then your password. Now you are typing on the VM:

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
exit
```

Connect again with the same `ssh` command (needed once so Docker works without `sudo`), then:

```bash
git clone https://github.com/TehCs-Prime/arXiv-AI-Research-Trends.git
cd arXiv-AI-Research-Trends
```

The VMs already have Python 3. On a VM always type `python3`.

### 7.3 Start the cluster

On the **master** VM, inside the project folder:

```bash
python3 run.py cloud master
```

On **each worker** VM, inside the project folder:

```bash
python3 run.py cloud worker
```

Each builds the Docker image the first time (5–10 minutes). The VM remembers its role: from now on
every `run.py` command on that VM uses the multi-machine setup. After a VM restarts its container
starts again by itself.

Back on the **master** VM:

```bash
python3 run.py status
```

It should list the workers by name:

```
Spark alive workers : 2  (worker1, worker2)
HDFS live DataNodes : 2
```

### 7.4 See the web pages

On the **master** VM's page in the portal: *Networking* → *Add inbound port rule*:
Source **My IP address**, Destination port ranges **`8080,9870,18080,4040`**, Name `web-ui` → *Add*.
Then open `http://<master public IP>:8080` in your browser: the Spark Master page with your worker
VMs (screenshot `21-multi-machine-ui.png`). HDFS is on port 9870 and finished jobs on port 18080.

### 7.5 Data and experiments (all on the master VM)

A bench on the full data takes hours, and closing your laptop would end the `ssh` session and stop it.
So run long commands inside **tmux**, which keeps running on the VM after you disconnect:

```bash
tmux new -s work            # start a session (reconnect later: tmux attach -t work)
python3 run.py download
python3 run.py sample --data data/arxiv-metadata-oai-snapshot.json --percent 10 25 50
python3 run.py load --data data/arxiv-metadata-oai-snapshot.json data/sample_10pct.jsonl data/sample_25pct.jsonl data/sample_50pct.jsonl
python3 run.py verify --dataset full
python3 run.py bench --workers 1 2 --repeats 3 --dataset full --label azure-2vm
python3 run.py bench --workers 2 --repeats 3 --dataset sample_10pct sample_25pct sample_50pct --label azure-2vm
python3 run.py plots
```

To leave tmux running, press **Ctrl+B**, then **D**. Use `--workers 1 2 3` if you have 3 worker VMs.
Load the data only after **all** worker VMs show up in `status`.

How long it took us (master + 2 worker VMs): download 2 minutes (Azure's network is fast), unzip +
samples + load about 15 minutes, `verify --dataset full` 33 minutes, the first bench 2 hours 40 minutes,
the second about 1 hour 20 minutes. Cloud cores are slower than a new laptop's (our VMs: about 3x
slower per core), so everything takes longer than on a laptop.

How `bench` works here: the worker VMs stay on, and for "N workers" Spark is told to use N of them
(each one executor with all its cores). The serial baseline runs on the master VM, limited to 1 CPU.

### 7.6 Copy the results to your laptop

In PowerShell/Terminal **on your laptop**, inside the project folder:

```bash
scp azureuser@<master public IP>:arXiv-AI-Research-Trends/results/benchmark.csv results/benchmark-azure-all.csv
scp -r azureuser@<master public IP>:arXiv-AI-Research-Trends/results/charts results/charts-azure
```

The VM's `benchmark.csv` starts with the rows that were in the repo when you cloned it (our laptop
results), then the new Azure rows. Keep only the Azure rows (column `label`), otherwise the laptop rows
are counted twice:

```bash
python -c "import csv;r=list(csv.DictReader(open('results/benchmark-azure-all.csv')));w=csv.DictWriter(open('results/benchmark-azure.csv','w',newline=''),r[0].keys());w.writeheader();w.writerows(x for x in r if x['label']=='azure-2vm')"
```

Then combine it with the laptop results: `python run.py plots --bench results/benchmark.csv results/benchmark-azure.csv`.
For the report, write down the region, VM size (vCPUs, RAM) and number of worker VMs.

### 7.7 Save your credit

- A running VM costs credit every hour. When you stop working, press **Stop** on each VM's page
  (then it costs almost nothing). *Start* them again later. The cluster comes back by itself;
  check with `python3 run.py status`.
- When the project is finished, delete the resource group **`cst435`**. That removes every VM, disk
  and network in one go.

### 7.8 If something goes wrong

| You see | Do this |
|---|---|
| `cannot find 'master' on the network` | The VMs are on different virtual networks, or the master VM is not named `master`. Recreate the worker VM on the master's network. |
| `this VM is named '...'. The master VM must be named 'master'` | Create the master VM again with the name `master`. |
| `'master' points to 127.0.1.1` | Run the `sudo sed ...` command it prints, then the same `cloud` command again. |
| `permission denied ... docker.sock` | You skipped the reconnect after `usermod`: type `exit`, `ssh` in again. |
| A worker is missing in `status` | On that worker VM: `docker compose -f docker-compose.cloud.yml logs --tail 30 worker`, and send the output to the code owner. |
| `up` waits for worker VMs and times out | A worker VM is stopped, or its container is not running: on it run `python3 run.py cloud worker` again. |
| The web page does not open | Check the inbound port rule (7.4). Your IP changes when you change network: edit the rule. |
| Back to normal on a VM | `python3 run.py cloud off` (stops the containers, forgets the role). |

---

## 8. Screenshots for the report

Save them in `docs/screenshots/` with these names:

| File | What to capture |
|---|---|
| `20-bench-running.png` | the terminal while `bench` runs, plus <http://localhost:8080> showing the workers |
| `21-multi-machine-ui.png` | Spark Master page listing workers from different computers (different IP addresses) |
| `22-speedup-chart.png` | `bench_runtime.png` and `bench_speedup.png` from the full data |
| `23-topic-trends.png` | `topics_heatmap.png` or `topics_rising.png` from the full data |
| `24-coauthor-graph.png` | `coauthor_communities.png`, or the graph opened in Gephi |

Windows: **Win + Shift + S** cuts a screenshot area (then paste in Paint and save).
Mac: **Cmd + Shift + 4**.

---

## 9. Demo flow (video)

About 6–8 minutes:

1. `python run.py up --workers 3`, then `docker ps`: one master + 3 workers.
2. <http://localhost:8080>: 4 alive workers. <http://localhost:9870>: 4 DataNodes and the dataset split into blocks.
3. `python run.py job topics --dataset sample_10pct` and, while it runs, <http://localhost:4040>:
   tasks spread over the 3 workers.
4. `python run.py verify --dataset sample_10pct`: Spark == serial.
5. Show the trend charts (heatmap, rising/falling, communities) and explain 2–3 findings.
6. Show the benchmark charts and explain the speedup, including why it is below ideal.
7. `python run.py down`.

---

## 10. Troubleshooting

| You see | Do this |
|---|---|
| `the 'docker' command was not found` | Install Docker Desktop, then **open a new** PowerShell/Terminal. |
| `Docker is installed but not running` | Open Docker Desktop and wait for *Engine running*. |
| `python` is not recognised (Windows) | Use `py run.py ...`, or reinstall Python with *Add to PATH* ticked. |
| `WARNING: Docker has 7.6 GB RAM; 4 workers may need ...` | Do the memory step in [Install](#2-install-once), or use fewer workers. |
| <http://localhost:8080> does not open, but `status` says the cluster runs | Happens after Windows sleep or `wsl --shutdown`: run `docker compose up -d --force-recreate master`, wait 30 s. |
| `port is already allocated` / `address already in use` | Another program uses 8080, 9870 or 18080. Close it, or restart the computer. |
| `up` waits and then says timed out | `python run.py down`, then `up` again. Check Docker Desktop has enough memory. |
| A job fails with `OutOfMemory` / `Killed` / `exit code 137` | Fewer workers, or more Docker memory. |
| Disk full | `python run.py down --wipe` deletes the cluster's copy of the data (load again later). Delete `data/arxiv.zip`. |
| `download` fails | Download manually from <https://www.kaggle.com/datasets/Cornell-University/arxiv> (needs a free Kaggle login), unzip into `data/`. |
| `verify` says `DIFFERENT` | Do not ignore it. Send `results/<dataset>/verify.txt` and the newest files in `results/logs/` to the code owner. |
| Anything else | Every run writes a log to `results/logs/`. Send the newest log and a screenshot of the error. |

To start again from zero: `python run.py down --wipe`, then `python run.py smoke`.

---

## 11. All commands

Add `--help` to any command for its options, e.g. `python run.py bench --help`.

| Command | Does |
|---|---|
| `python run.py smoke` | Full self-test on a tiny file (≈2 min; first time 5–10 min) |
| `python run.py up --workers N` | Start master + N workers (1–4); waits until HDFS and Spark are ready |
| `python run.py status` | Running containers, alive workers, loaded datasets |
| `python run.py down [--wipe]` | Stop everything (`--wipe` also deletes the loaded data) |
| `python run.py download [--dest DIR]` | Download + unzip the arXiv dataset |
| `python run.py sample --data FILE --percent 10 25 50` | Make reproducible samples |
| `python run.py load --data FILE [FILE ...]` | Copy data into HDFS (start all workers first) |
| `python run.py job topics\|coauthor\|terms --dataset NAME` | One Spark run → `results/NAME/<job>_spark.tsv` |
| `python run.py baseline topics\|coauthor\|terms --dataset NAME` | One serial run (1 CPU) → `results/NAME/<job>_serial.tsv` |
| `python run.py verify --dataset NAME` | All jobs on Spark and serially; PASS if identical |
| `python run.py bench --workers 1 2 3 --repeats 3 --dataset NAME [NAME ...] --label X` | Timings → `results/benchmark.csv` |
| `python run.py plots [--dataset NAME] [--bench CSV ...]` | Charts + tables → `results/charts/` |
| `python3 run.py cloud master\|worker\|off` | Multi-machine: give this VM its role ([section 7](#7-multiple-computers)) |

Options of `up` and `bench` for the worker size (defaults suit a 16 GB laptop; keep them the same
for every run you compare): `--worker-cpus 2`, `--worker-mem 2560m`, `--worker-cores 2`,
`--worker-spark-mem 1g`.

---

## 12. Data source

**arXiv Dataset** by Cornell University, on Kaggle:
<https://www.kaggle.com/datasets/Cornell-University/arxiv> (licence CC0: public domain).
One JSON record per paper: id, title, authors, abstract, categories, submission dates.
We used version 315 (snapshot of 5 Dec 2026, 3,283,256 papers).

A paper counts as **AI** if any of its categories is `cs.AI`, `cs.LG`, `cs.CL`, `cs.CV` or `stat.ML`.
Its month is the date of its **first** version. Topics and their keywords are in
`config/topics.json`, and the words ignored by the `terms` job are in `config/stopwords.txt`.
Both are plain text files you can read.
