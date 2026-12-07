# Screenshot checklist

Save files to `docs/screenshots/` with the given name. Tick when captured.

## Code owner (during development)

| ✓ | File | What to capture | Report section |
|---|---|---|---|
| [x] | 01-image-build.png | Docker image build finished successfully | Installation |
| [x] | 02-docker-ps.png | `docker ps` showing master + workers running | Installation / Deployment |
| [x] | 03-spark-master-ui.png | Spark Master web UI listing the alive workers | Deployment |
| [x] | 04a-hdfs-datanodes.png | HDFS NameNode web UI: live DataNodes | Deployment |
| [x] | 04b-hdfs-data.png | HDFS file browser: uploaded 1% / 10% samples (+ block list) | Deployment / Data |
| [x] | 05-spark-example.png | Spark's built-in example job output (proof the install works) | Installation |
| [x] | 06a-job-topics-stages.png | Topic job stages/tasks (History Server) | Algorithm / Output |
| [x] | 06b-job-topics-executors.png | Topic job tasks split across workers, driver 0 tasks | Algorithm / Deployment |
| [x] | 07-job-coauthor-done.png | Co-author job finished | Output |
| [x] | 08-verify-pass.png | `run.py verify` (4 workers): Spark output == serial output, all 3 jobs | Output / Findings |
| [x] | 08b-verify-pass-1worker.png | Same verify with 1 worker (slower Spark, same output) | Findings |
| [x] | 09-first-charts.png | First topic-trend chart from a sample run (copy of results/charts/sample_10pct/topics_rising.png) | Output |
| [x] | 10-error-locality-any.png | Data-locality bug: all tasks locality ANY (workers registered by IP) | Challenges |
| [x] | 10-error-locality-fixed.png | After fix (register by hostname): tasks NODE_LOCAL | Challenges |
| [ ] | 10-error-*.png | Any further notable error (one per challenge worth discussing) | Challenges |

## Full runs (code owner, since 6 Dec)

| ✓ | File | What to capture | Report section |
|---|---|---|---|
| [x] | 20-bench-running.png | `run.py bench` window (laptop, 7 Dec) | Experimental setup |
| [x] | 21-multi-machine-ui.png | Spark Master UI with workers from different machines/IPs | Deployment |
| [x] | 22-speedup-chart.png (+ 22b speedup, 22c data size) | Speedup / run-time charts (copies of results/charts/benchmark, laptop 7 Dec) | Results |
| [x] | 23-topic-trends.png (+ 23b rising) | Final topic-trend chart (full data; copy of results/charts/full/topics_heatmap.png) | Results |
| [x] | 24-coauthor-graph.png | Co-authorship community graph (copy of results/charts/full/coauthor_communities.png) | Results |
