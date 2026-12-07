"""Text evidence from the Spark History Server (run inside the master container).

Usage (laptop):  docker compose exec -T master python3 /opt/work/tools/history_report.py --since 2026-12-07T04:14
Usage (cloud VM): docker compose -f docker-compose.cloud.yml exec -T master python3 /opt/work/tools/history_report.py
Times are UTC.

For every finished application since --since (ISO time, optional): name, start time,
duration, executors (host, cores, tasks) and task locality counts. Output: TSV on stdout.
"""
import argparse
import collections
import json
import urllib.request

BASE = "http://localhost:18080/api/v1"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


ap = argparse.ArgumentParser()
ap.add_argument("--since", default="", help="only apps that started at/after this time, e.g. 2026-12-07T00:00")
ap.add_argument("--limit", type=int, default=1000)
a = ap.parse_args()

apps = get("/applications?limit=%d" % a.limit)
print("start\tapp_id\tname\tduration_s\texecutors\thosts(cores:tasks)\tlocality")
for app in sorted(apps, key=lambda x: x["attempts"][0]["startTime"]):
    att = app["attempts"][0]
    start = att["startTime"][:19]
    if a.since and start < a.since:
        continue
    try:
        ex = [e for e in get("/applications/%s/allexecutors" % app["id"]) if e["id"] != "driver"]
        stages = get("/applications/%s/stages?details=true" % app["id"])
    except Exception as e:  # noqa: BLE001
        print("%s\t%s\t%s\t-\t-\t-\terror %s" % (start, app["id"], app["name"], e))
        continue
    loc = collections.Counter(t["taskLocality"] for s in stages for t in (s.get("tasks") or {}).values())
    hosts = ", ".join("%s(%d:%d)" % (e["hostPort"].split(":")[0], e["totalCores"], e["totalTasks"])
                      for e in sorted(ex, key=lambda e: e["hostPort"]))
    print("%s\t%s\t%s\t%.1f\t%d\t%s\t%s" % (start, app["id"], app["name"], att["duration"] / 1000.0,
                                         len(ex), hosts, " ".join("%s=%d" % kv for kv in sorted(loc.items()))))
