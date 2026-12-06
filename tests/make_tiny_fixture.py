"""Writes tests/fixtures/tiny.jsonl: hand-made papers in the Kaggle arXiv format.

Each paper exists to test one rule (see the 'why' comments). Run:
  python tests/make_tiny_fixture.py
"""
import json
import os


def paper(pid, cats, created, title, abstract, authors):
    return {
        "id": pid, "submitter": "x", "authors": ", ".join(" ".join(a[1:2] + a[:1]) for a in authors),
        "title": title, "comments": None, "journal-ref": None, "doi": None, "report-no": None,
        "categories": cats, "license": None, "abstract": abstract,
        "versions": [{"version": "v%d" % (i + 1), "created": c} for i, c in enumerate(created)],
        "update_date": "2024-01-01", "authors_parsed": [a + [""] for a in authors],
    }


A = ["Vaswani", "Ashish"]
B = ["Shazeer", "Noam"]
C = ["Parmar", "Niki"]
BIG = [["Author%02d" % i, "X."] for i in range(35)]

PAPERS = [
    # why: plain AI paper; transformers via 'Transformer' + 'self-attention'; 3 authors -> 3 pairs
    paper("1706.03762", "cs.CL cs.LG", ["Mon, 12 Jun 2017 17:57:34 GMT", "Wed, 6 Dec 2017 03:30:32 GMT"],
          "Attention Is All You Need",
          "We propose the Transformer, based solely on self-attention.", [A, B, C]),
    # why: same pair A-B again -> count 2; CNN + ResNet = one topic counted once; v1 date used
    paper("1512.03385", "cs.CV", ["Thu, 10 Dec 2015 19:51:55 GMT"],
          "Deep Residual Learning",
          "Convolutional neural networks (CNNs) such as ResNet\nare deep.", [A, B]),
    # why: NOT an AI category -> ignored by both jobs even though it says 'transformer'
    paper("0704.0001", "hep-ph", ["Mon, 2 Apr 2007 19:18:42 GMT"],
          "Power transformer physics", "A transformer for the grid.", [A, C]),
    # why: 35 authors > 30 -> no pairs, but still counted for topics (reinforcement learning)
    paper("1312.5602", "cs.LG", ["Thu, 19 Dec 2013 16:00:08 GMT"],
          "Playing Atari with Deep Reinforcement Learning", "Q-learning on Atari.", BIG),
    # why: cross-listed (math.OC + stat.ML) counts as AI; plural 'GANs'; 'transformation' must NOT match
    paper("1406.2661", "math.OC stat.ML", ["Tue, 10 Jun 2014 18:58:17 GMT"],
          "Generative Adversarial Nets", "GANs learn a transformation of noise.",
          [["Goodfellow", "Ian J."], ["Bengio", "Yoshua"]]),
    # why: accents/dots: 'Müller, J.' == 'Muller, J.'  and 'Berger, E.L.' == 'Berger, E. L.'
    paper("2001.00001", "cs.AI", ["Wed, 1 Jan 2020 00:00:01 GMT"],
          "Self supervised LLMs", "Large language models (LLMs) and self-supervised learning.",
          [["Müller", "J."], ["Berger", "E.L."]]),
    paper("2001.00002", "cs.AI", ["Fri, 3 Jan 2020 10:00:00 GMT"],
          "Another paper", "Nothing matches here.",
          [["Muller", "J."], ["Berger", "E. L."], ["Müller", "J."]]),
    # why: no versions -> no month -> skipped by Job 1; still has pairs for Job 2
    dict(paper("2001.00003", "cs.LG", [], "No date", "A GNN paper.", [B, C]), versions=[]),
]


def main():
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "tiny.jsonl")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for p in PAPERS:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
        f.write("\n")                      # why: empty line -> skipped
        f.write("{this is not json\n")     # why: broken line -> skipped, no crash
    print("wrote", out)


if __name__ == "__main__":
    main()
