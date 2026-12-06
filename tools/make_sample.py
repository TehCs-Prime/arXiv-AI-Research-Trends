"""Make reproducible percentage samples of the arXiv JSON-lines file (stdlib only).

A paper is kept in the p% sample if  crc32(paper id) mod 10000 < p * 100.
 - fair: the hash spreads papers evenly over years and categories
   (the file is ordered by id, NOT by date, so "first N lines" would be biased)
 - reproducible: everyone gets exactly the same sample from the same input
 - nested: the 1% sample is a subset of the 10% sample, which is a subset of 25%, ...

  python tools/make_sample.py --input data/arxiv-metadata-oai-snapshot.json --percents 1 10
  -> data/sample_01pct.jsonl, data/sample_10pct.jsonl
"""
import argparse
import os
import re
import time
import zlib

_ID = re.compile(r'"id"\s*:\s*"([^"]+)"')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True)
    ap.add_argument("--percents", type=float, nargs="+", default=[1, 10, 25, 50, 75])
    ap.add_argument("--outdir", default=None, help="default: same folder as --input")
    args = ap.parse_args()

    outdir = args.outdir or os.path.dirname(os.path.abspath(args.input))
    percents = sorted(set(args.percents))
    for p in percents:
        if not 0 < p < 100:
            ap.error("percents must be between 0 and 100 (use the full file for 100%%)")

    outs = {}
    for p in percents:
        name = "sample_%02dpct.jsonl" % p if p == int(p) else "sample_%gpct.jsonl" % p
        outs[p] = [os.path.join(outdir, name), None, 0]  # path, file, lines written
    t0 = time.time()
    total = 0
    try:
        for o in outs.values():
            o[1] = open(o[0], "w", encoding="utf-8", newline="\n")
        with open(args.input, encoding="utf-8") as f:
            for line in f:
                m = _ID.search(line, 0, 200)  # "id" is the first field of every record
                if not m:
                    continue
                total += 1
                bucket = zlib.crc32(m.group(1).encode("utf-8")) % 10000
                for p, o in outs.items():
                    if bucket < p * 100:
                        o[1].write(line if line.endswith("\n") else line + "\n")
                        o[2] += 1
    finally:
        for o in outs.values():
            if o[1]:
                o[1].close()

    print("input papers: %d (%.0f s)" % (total, time.time() - t0))
    for p, (path, _, n) in outs.items():
        print("%5g%%  %9d papers  %7.1f MB  %s" % (p, n, os.path.getsize(path) / 1e6, path))


if __name__ == "__main__":
    main()
