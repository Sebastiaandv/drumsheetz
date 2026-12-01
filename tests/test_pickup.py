"""Opmaat (korte eerste maat) en maatwissels."""
import pathlib
import sys
import unittest
from fractions import Fraction as Fr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from drumsheetz.arrange import arrange  # noqa: E402
from drumsheetz.musicxml import to_musicxml  # noqa: E402
from drumsheetz.parser import parse_text  # noqa: E402
from drumsheetz.rows import NotationError  # noqa: E402

SONG = """titel: Opmaat
tempo: 100

groove opm:
  SD: ------------x-x-

groove b2:
  HH: x---x-x-----x---
  SD: ------------x---
  BD: x---x-x-x---x---

[Intro]
  1 opm opmaat=1
  3 b2
  1 b2 maat=2/2
[Couplet] maat=4/4
  2 b2
"""


class PickupTest(unittest.TestCase):
    def score(self, text=SONG):
        song, book, _ = parse_text(text, "t.drum")
        return arrange(song, book)

    def test_pickup_is_the_last_beat_and_not_counted(self):
        sc = self.score()
        first = sc.measures[0]
        self.assertTrue(first.pickup)
        self.assertEqual((first.bar.meter.num, first.bar.meter.den), (1, 4))
        self.assertEqual(len(first.bar.hits), 2)                       # x-x- van de laatste tel
        self.assertEqual(min(h.pos for h in first.bar.hits), 0)
        self.assertEqual(sc.measures[1].number, 1)                     # de maat na de opmaat is maat 1
        couplet = next(m for m in sc.measures if m.section == "Couplet")
        self.assertEqual(couplet.number, 5)
        self.assertAlmostEqual(sc.seconds(), (1 + 4 * 3 + 4 + 4 * 2) * 60 / 100)

    def test_musicxml_shows_4_4_on_a_short_implicit_measure(self):
        xml, _ = to_musicxml(self.score())
        self.assertIn('<measure number="0" implicit="yes">', xml)
        first = xml.split('<measure number="0" implicit="yes">')[1].split("</measure>")[0]
        self.assertIn("<beats>4</beats><beat-type>4</beat-type>", first)
        self.assertIn("<beats>2</beats><beat-type>2</beat-type>", xml)
        self.assertEqual(xml.count("<beats>4</beats><beat-type>4</beat-type>"), 2)   # begin + terug na 2/2

    def test_eighth_note_pickup_and_errors(self):
        sc = self.score(SONG.replace("opmaat=1", "opmaat=3/8"))
        self.assertEqual((sc.measures[0].bar.meter.num, sc.measures[0].bar.meter.den), (3, 8))
        with self.assertRaises(NotationError):
            self.score(SONG.replace("opmaat=1", "opmaat=4"))
        with self.assertRaises(NotationError):
            self.score(SONG.replace("opmaat=1", "opmaat=een"))


class SilentPickupTest(unittest.TestCase):
    def test_silent_pickup_is_a_quarter_rest(self):
        from drumsheetz.library import builtin_book
        song, book, _ = parse_text("titel: S\n[Intro]\n  1 rust opmaat=1\n  4 rock\n", "s.drum", builtin_book())
        sc = arrange(song, book)
        self.assertTrue(sc.measures[0].pickup)
        self.assertEqual(sc.measures[1].number, 1)
        xml, _ = to_musicxml(sc)
        first = xml.split('implicit="yes">')[1].split("</measure>")[0]
        self.assertIn("<rest/>", first)
        self.assertIn("<type>quarter</type>", first)
        self.assertNotIn('measure="yes"', first)


class FillStartTest(unittest.TestCase):
    def test_open_hihat_and_foot_splash_get_their_own_sound_number(self):
        import re
        from drumsheetz.library import builtin_book
        t = "titel: X\ngroove a:\n  HH: x-o-x-o-\n  HF: x-o-x-o-\n[A] 1 a\n"
        song, book, _ = parse_text(t, "x.drum", builtin_book())
        xml, _ = to_musicxml(arrange(song, book))
        names = re.findall(r"<instrument-name>([^<]*)</instrument-name>", xml)
        pitch = dict(zip(names, re.findall(r"<midi-unpitched>(\d+)", xml)))
        self.assertNotEqual(pitch["hi-hat open"], pitch["hi-hat voet-splash"])
        self.assertEqual(pitch["hi-hat voet-splash"], pitch["hi-hat met de voet (dicht)"])

    def test_hihat_foot_x_X_o_O(self):
        from drumsheetz.library import builtin_book
        song, book, _ = parse_text("titel: X\ngroove v:\n  HF: x-X-o-O-\n[A] 1 v\n", "x.drum", builtin_book())
        hits = sorted(arrange(song, book).measures[0].bar.hits, key=lambda h: h.pos)
        self.assertEqual([(h.instr.code, ">" in h.mods) for h in hits],
                         [("HF", False), ("HF", True), ("HS", False), ("HS", True)])
        self.assertTrue(all(h.is_foot for h in hits))

    def test_empty_foot_row_stops_groove_kick(self):
        from drumsheetz.library import builtin_book
        base = ("titel: X\ngroove main:\n  HH: x-x-x-x-x-x-x-x-\n  BD: x--x---xx--x---x\n"
                "fill f3:\n  vanaf: 3e\n  SD: 3&:z 4 4e\n%s\n[C]\n  2 main fill f3\n")
        def kicks(extra):
            song, book, _ = parse_text(base % extra, "x.drum", builtin_book())
            bar = arrange(song, book).measures[-1].bar
            return sorted(h.pos for h in bar.hits if h.instr.code == "BD")
        self.assertIn(Fr(15, 4), kicks(""))                     # zonder voetrij loopt de bassdrum door
        self.assertEqual(kicks("  BD: -"), [0, Fr(3, 4), Fr(7, 4), 2])   # met 'BD: -' stopt hij vanaf 3e

    def test_vanaf_takes_the_whole_bar(self):
        text = ("titel: F\ngroove g:\n  RD: *8\n  BD: 1 3\nfill k:\n  vanaf: 1\n  BD: 2 3 4\nfill k2:\n  BD: 2 3 4\n"
                "[A] 2 g fill k\n[B] 2 g fill k2\n")
        song, book, _ = parse_text(text, "f.drum")
        sc = arrange(song, book)
        fa = [m for m in sc.measures if m.section == "A"][-1]
        fb = [m for m in sc.measures if m.section == "B"][-1]
        self.assertEqual(sorted(str(h.pos) for h in fa.bar.hits), ["1", "2", "3"])          # alleen BD 2 3 4
        self.assertTrue(any(h.instr.code == "RD" and h.pos == 0 for h in fb.bar.hits))   # zonder vanaf: groove op tel 1


class RowsUnderLineTest(unittest.TestCase):
    def test_rows_under_a_line_and_fill(self):
        text = ("titel: R\nmaat: 6/8\ngroove couplet:\n  HH: *6\n  SD: 4\n  BD: 1\n"
                "[A]\n  2 \"Playful\" klein\n    HH: x-x-x-\n    BD: x-----\n    fill:\n    T1: x-x---\n"
                "[B]\n  2 couplet\n    HH: x--x--\n")
        song, book, _ = parse_text(text, "r.drum")
        sc = arrange(song, book)
        a = [m for m in sc.measures if m.section == "A"]
        self.assertEqual({h.instr.code for h in a[0].bar.hits}, {"HH", "BD"})
        self.assertIn("T1", {h.instr.code for h in a[-1].bar.hits})                  # de fill
        b = [m for m in sc.measures if m.section == "B"][0]
        codes = {h.instr.code for h in b.bar.hits}
        self.assertEqual(codes, {"HH", "SD", "BD"})                                   # variant: SD/BD uit couplet
        self.assertEqual(len([h for h in b.bar.hits if h.instr.code == "HH"]), 2)

    def test_rows_without_a_line_give_a_clear_error(self):
        with self.assertRaises(NotationError):
            parse_text("titel: R\n[A]\n    HH: x-x-\n", "r.drum")


class BrushTest(unittest.TestCase):
    def test_brush_patterns_and_text(self):
        text = "titel: B\n[A] 2 brushballad brushes\n[B] 2 brushswing fill brushfill\n[C] 2 brushbossa\n[D] 1 brushwals\n[E] 1 rock stokken\n"
        from drumsheetz.library import builtin_book
        song, book, _ = parse_text(text, "b.drum", builtin_book())
        sc = arrange(song, book)
        codes = {h.instr.code for m in sc.measures for h in m.bar.hits}
        self.assertIn("SW", codes)
        xml, _ = to_musicxml(sc)
        self.assertIn("<notehead>slash</notehead>", xml)
        self.assertIn(">Brushes<", xml)
        self.assertIn(">Sticks<", xml)


class BoxedTextTest(unittest.TestCase):
    def test_text_after_section_box(self):
        from drumsheetz.library import builtin_book
        from drumsheetz import countplace as CP
        text = ('titel: E\n[Intro] 1 rock\n[Ending] "Herhalen tot stop"\n'
                '  1 rock "Basic groove" crash\n')
        song, book, _ = parse_text(text, "e.drum", builtin_book())
        xml, off = to_musicxml(arrange(song, book))
        self.assertIn('<rehearsal enclosure="rectangle" font-size="12.5">Ending</rehearsal>', xml)   # gewoon blokje, zoals [A]
        self.assertEqual([v["label"] for v in off.boxed.values()], ["Ending"])
        body = ("<StaffText>\n<text><i>Basic groove</i></text>\n</StaffText>\n"
                "<StaffText>\n<text><i>Herhalen tot stop</i></text>\n</StaffText>\n"
                "<RehearsalMark>\n<text>Ending</text>\n</RehearsalMark>\n<Chord>\n</Chord>\n")
        info = {"label": "Ending", "text": "Herhalen tot stop", "block": 12.5, "size": 10}
        out, ok = CP.style_boxed(body, info, -5.0, 3.0)
        self.assertTrue(ok)
        self.assertIn("<RehearsalMark>\n<text>Ending</text>\n</RehearsalMark>", out)   # blokje onveranderd
        self.assertIn('<offset x="3.0" y="-2"/>', out)
        self.assertLess(out.index("Basic groove"), out.index("Herhalen"))
        self.assertLess(out.index("Herhalen"), out.index("<RehearsalMark>"))
        again, _ = CP.style_boxed(out, info, -5.0, 3.0)
        self.assertNotIn("&#160;", again)
        self.assertNotIn("frameType", again)                         # geen kader om de tekst (botst in MuseScore 4)
        self.assertEqual(again.count("<StaffText>"), 2)


if __name__ == "__main__":
    unittest.main()
