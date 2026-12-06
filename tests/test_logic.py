"""Checks the shared job logic on the tiny hand-made sample.

  python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "jobs"))
import logic   # noqa: E402
import serial  # noqa: E402

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "tiny.jsonl")
TOPICS = os.path.join(ROOT, "config", "topics.json")


class TestTopics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.counts = serial.run_topics(FIXTURE, TOPICS)

    def test_totals_per_month(self):
        # 6 AI papers with a date; hep-ph paper and undated paper are excluded
        totals = {m: n for (t, m), n in self.counts.items() if t == logic.ALL_AI}
        self.assertEqual(totals, {"2017-06": 1, "2015-12": 1, "2013-12": 1,
                                  "2014-06": 1, "2020-01": 2})

    def test_topic_matches(self):
        c = self.counts
        self.assertEqual(c[("transformers", "2017-06")], 1)       # first version month, not v2
        self.assertEqual(c[("convolutional networks", "2015-12")], 1)  # CNN + ResNet counted once
        self.assertEqual(c[("reinforcement learning", "2013-12")], 1)
        self.assertEqual(c[("generative adversarial networks", "2014-06")], 1)  # plural GANs
        self.assertEqual(c[("large language models", "2020-01")], 1)  # LLMs
        self.assertEqual(c[("self-supervised learning", "2020-01")], 1)  # 'self supervised' == 'self-supervised'

    def test_no_false_matches(self):
        topics = {t for (t, m) in self.counts}
        self.assertNotIn("transformers", {t for (t, m) in self.counts if m == "2014-06"})  # 'transformation'
        self.assertNotIn("graph neural networks", topics)  # only in the undated paper
        self.assertNotIn(("transformers", "2007-04"), self.counts)  # non-AI paper


class TestCoauthor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.counts = serial.run_coauthor(FIXTURE, logic.MAX_AUTHORS)

    def test_pairs(self):
        self.assertEqual(self.counts, {
            ("ashish vaswani", "noam shazeer"): 2,   # papers 1 and 2
            ("ashish vaswani", "niki parmar"): 1,
            ("niki parmar", "noam shazeer"): 2,      # paper 1 + undated paper
            ("ian j goodfellow", "yoshua bengio"): 1,
            ("e l berger", "j muller"): 2,           # accents/dots unified, duplicate author ignored
        })

    def test_clean_author(self):
        self.assertEqual(logic.clean_author(["Müller", "J.", ""]), "j muller")
        self.assertEqual(logic.clean_author(["Berger", "E.L.", ""]), "e l berger")
        self.assertIsNone(logic.clean_author(["", "", ""]))


class TestTerms(unittest.TestCase):
    STOP = logic.load_stopwords(os.path.join(ROOT, "config", "stopwords.txt"))

    def terms(self, title, abstract=""):
        return logic.terms_of({"title": title, "abstract": abstract}, self.STOP)

    def test_bigrams_and_trigrams(self):
        t = self.terms("Chain-of-Thought Prompting for Large Language Models")
        self.assertIn("chain of thought", t)          # middle stop word allowed in 3-word terms
        self.assertIn("large language models", t)
        self.assertIn("language models", t)
        self.assertNotIn("chain of", t)               # 2-word terms with a stop word are dropped
        self.assertNotIn("prompting for", t)

    def test_math_and_filler_removed(self):
        t = self.terms("We propose a novel method", "A bound $O(n^2)$ holds for sparse graphs.")
        self.assertNotIn("we propose", t)
        self.assertNotIn("n2", " ".join(t))           # LaTeX formula removed
        self.assertIn("sparse graphs", t)

    def test_once_per_paper_and_totals(self):
        counts = serial.run_terms(FIXTURE, os.path.join(ROOT, "config", "stopwords.txt"))
        totals = {y: n for (t, y), n in counts.items() if t == logic.ALL_AI}
        self.assertEqual(totals, {"2017": 1, "2015": 1, "2013": 1, "2014": 1, "2020": 2})
        self.assertEqual(counts[("residual learning", "2015")], 1)
        self.assertEqual(counts[("language models", "2020")], 1)  # title+abstract, counted once
        self.assertNotIn(("power transformer", "2007"), counts)    # non-AI paper ignored


if __name__ == "__main__":
    unittest.main()
