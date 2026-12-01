"""Rusten volgens de gewone notatieregels: lege tellen samenvoegen waar dat hoort."""
import pathlib
import sys
import unittest
from fractions import Fraction as Fr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from drumsheetz.kit import KIT  # noqa: E402
from drumsheetz.patterns import Hit  # noqa: E402
from drumsheetz.rhythm import voice_events  # noqa: E402
from drumsheetz.rows import parse_meter  # noqa: E402

N = {"whole": "1", "half": "2", "quarter": "4", "eighth": "8", "16th": "16"}


def seq(meter, *pos):
    evs = voice_events([Hit(Fr(p), KIT["SD"]) for p in pos], parse_meter(meter))
    return " ".join(("n" if e.hits else "r") + N[e.type] + "." * e.dots for e in evs)


class RestTest(unittest.TestCase):
    def test_four_four(self):
        self.assertEqual(seq("4/4", 0), "n4 r4 r2")                # niet drie kwartrusten
        self.assertEqual(seq("4/4", 3), "r2 r4 n4")
        self.assertEqual(seq("4/4", 2), "r2 n4 r4")
        self.assertEqual(seq("4/4", 0, 3), "n4 r4 r4 n4")          # tel 2-3: nooit over het midden
        self.assertEqual(seq("4/4", Fr(1, 2)), "r8 n8 r4 r2")

    def test_three_four_only_beats_one_two(self):
        self.assertEqual(seq("3/4", 0), "n4 r4 r4")
        self.assertEqual(seq("3/4", 2), "r2 n4")

    def test_compound(self):
        self.assertEqual(seq("12/8", 0), "n4. r4. r2.")
        self.assertEqual(seq("12/8", Fr(9, 2)), "r2. r4. n4.")
        self.assertEqual(seq("6/8", 0), "n4. r4.")

    def test_untouched(self):
        self.assertEqual(seq("7/8 (2+2+3)", 0), "n4 r4 r4.")
        self.assertEqual(seq("2/2", 0), "n2 r2")


class StarTest(unittest.TestCase):
    def test_star_n_per_bar(self):
        from drumsheetz.rows import NotationError, parse_count_bar
        pos = lambda t, m: [p for p, _ in parse_count_bar(t, parse_meter(m))]   # noqa: E731
        self.assertEqual(pos("*6", "6/8"), pos("*8", "6/8"))
        self.assertEqual(len(pos("*12", "6/8")), 12)
        self.assertEqual(pos("*12", "12/8"), pos("*8", "12/8"))
        with self.assertRaises(NotationError) as cm:
            pos("*5", "6/8")
        self.assertIn("In 6/8", cm.exception.msg)


class TrailingBarlineTest(unittest.TestCase):
    def test_trailing_double_bar_is_not_an_empty_bar(self):
        from drumsheetz.rows import split_bars
        self.assertEqual(split_bars("x-x-||"), ["x-x-"])
        self.assertEqual(split_bars("x-x-||x---"), ["x-x-", "x---"])


if __name__ == "__main__":
    unittest.main()
