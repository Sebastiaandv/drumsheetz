"""Tests voor het plaatsen van de 'N×'-tellers bij de %-tekens (drumsheetz/countplace.py)."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from drumsheetz import countplace as CP  # noqa: E402

SP = 1.75 / 25.4 * 3600   # spatium (1,75 mm) in .mpos-eenheden (3600 per inch, zoals MuseScore)
FULL = 26929.0             # een volle regel: 7,48 inch bedrukbaar (A4)
H = 3000                   # hoogte van een 'regel' in .mpos: bewust NIET 4 spatiums (zoals bij MuseScore 4)


def mpos(measures):
    rows = "".join(f'<element id="{i}" x="{x}" y="{y}" sx="{w}" sy="{H}" page="{p}"/>' for i, (x, y, w, p) in enumerate(measures))
    return f"<score><elements>{rows}</elements></score>"


def mscx(n, mm=None, count_in=()):
    """Een minimaal .mscx met n maten op balk 1; mm=(na maat, lengte) voegt een rustgroep-samenvatting toe."""
    ms = []
    for i in range(n):
        body = "<Measure><voice>"
        if i in count_in:
            body += "<StaffText><text><i>3×</i></text></StaffText>"
        ms.append(body + "<Rest/></voice></Measure>")
        if mm and i == mm[0]:
            ms.append(f'<Measure len="16/4"><multiMeasureRest>{mm[1]}</multiMeasureRest><voice><Rest/></voice></Measure>')
    return ("<museScore><Score><Style><Spatium>1.75</Spatium></Style><Part></Part><Staff id=\"1\">"
            + "".join(ms) + "</Staff></Score></museScore>")


def full(measures):
    """Maak van de maten een volle regel (laatste maat loopt door tot de rechterkantlijn)."""
    out = list(measures)
    x, y, w, p = out[-1]
    out[-1] = (x, y, 1000 + FULL - x, p)
    return out


class PlanTest(unittest.TestCase):
    def test_centered_above_and_tight_beside(self):
        # regel met drie maten; de middelste (met de teller) loopt van 4000 tot 8000, segment op 4300
        M = [(1000, 5000, 3000, 0), (4000, 5000, 4000, 0), (8000, 5000, 3000, 0)]
        S = [(1900, 5000, 0, 0), (4300, 5000, 0, 0), (8300, 5000, 0, 0)]
        sp_ = mpos([(x, y, 0, p) for x, y, _, p in S])
        text = mscx(3, count_in=(1,))
        tw = CP.text_width_sp(2, 10.0, 1.75)                     # '3×'
        c = (6000 - 4300) / SP                                    # midden van de maat t.o.v. het segment
        g = CP.GLYPH_HALF + CP.GAP
        # altijd links uitgelijnd (MuseScore 4 negeert uitlijning): de beginplek wordt zelf uitgerekend
        for mode, x in (("boven", c - tw / 2), ("rechts", c + g), ("links", c - g - tw)):
            p = CP.plan(text, mpos(full(M)), sp_, {1: (1, "3×")}, mode)[1]
            self.assertEqual(p["align"], "left", mode)
            self.assertAlmostEqual(p["x"], x, places=3, msg=mode)
            self.assertEqual(p["need"], 0.0)
        links = CP.plan(text, mpos(full(M)), sp_, {1: (1, "3×")}, "links")[1]
        self.assertAlmostEqual(links["x"] + tw, c - g, places=3)    # eindigt strak links van het %-teken
        new, n = CP.apply(text, {1: CP.plan(text, mpos(full(M)), sp_, {1: (1, "3×")}, "boven")[1]})
        self.assertEqual(n, 1)
        self.assertIn("<align>left,baseline</align>", new)
        self.assertNotIn("<stretch>", new)

    def test_too_narrow_asks_for_room_and_falls_back_to_above(self):
        M = [(1000, 5000, 3000, 0), (4000, 5000, 1100, 0)]       # maat van 4,4 spatium: '3×' past er niet naast
        S = mpos([(1900, 5000, 0, 0), (4200, 5000, 0, 0)])
        p = CP.plan(mscx(2, count_in=(1,)), mpos(full(M + [(5100, 5000, 1000, 0)])), S, {1: (1, "3×")}, "rechts")[1]
        self.assertGreater(p["need"], 0)
        a = CP.above(p)
        self.assertEqual((a["align"], a["y"]), ("left", CP.Y_ABOVE))
        self.assertAlmostEqual(a["x"], p["center"] - p["tw"] / 2)
        st = CP.add_stretch(mscx(2, count_in=(1,)), {1: 1.4})
        self.assertIn("<stretch>1.4</stretch>", st)

    def test_multi_measure_rest_shifts_the_numbering(self):
        # bestand: maat 0, samenvatting (4 maten rust), maat 1, 2, 3, dan maat 4 (met teller)
        text = mscx(5, mm=(0, 4), count_in=(4,))
        self.assertEqual(CP.display_map(text), [0, 0, 0, 0, 1])
        M = [(1000, 5000, 6000, 0), (7000, 5000, 4000, 0)]      # getekend: rustgroep + de maat met de teller
        S = mpos([(1500, 5000, 0, 0), (7300, 5000, 0, 0)])
        p = CP.plan(text, mpos(full(M + [(11000, 5000, 1000, 0)])), S, {4: (1, "3×")}, "boven")
        self.assertAlmostEqual(p[4]["center"], (9000 - 7300) / SP, places=3)

    def test_two_bar_repeat_centers_on_the_middle_barline(self):
        M = [(1000, 5000, 3000, 0), (4000, 5000, 3000, 0), (7000, 5000, 3000, 0)]
        S = mpos([(1900, 5000, 0, 0), (4300, 5000, 0, 0), (7300, 5000, 0, 0)])
        p = CP.plan(mscx(4, count_in=(1,)), mpos(full(M + [(10000, 5000, 1000, 0)])), S, {1: (2, "4×")}, "boven")[1]
        self.assertAlmostEqual(p["center"], (7000 - 4300) / SP, places=3)  # maatstreep tussen maat 1 en 2

    def test_first_measure_of_a_line_starts_after_the_clef(self):
        M = [(1000, 5000, 5000, 0)]                               # eerste maat van de regel: sleutel/maatsoort ervoor
        S = mpos([(2500, 5000, 0, 0)])
        p = CP.plan(mscx(2, count_in=(0,)), mpos(full(M + [(6000, 5000, 1000, 0)])), S, {0: (1, "3×")}, "boven")[0]
        x1 = 2500 - CP.LEAD * SP
        self.assertAlmostEqual(p["center"], ((x1 + 6000) / 2 - 2500) / SP, places=3)

    def test_scale_does_not_come_from_the_line_height(self):
        # MuseScore 4 geeft als hoogte de hele regel; de schaal moet uit de spatium (mm) en de paginabreedte komen
        M = full([(1417, 5000, 4000, 0), (5417, 5000, 4000, 0)])
        sp, dpi = CP.units_per_spatium([(x, y, w, H, p) for x, y, w, p in M], 1.75)
        self.assertEqual(dpi, 3600.0)
        self.assertAlmostEqual(sp, SP, places=3)

    def test_pages_numbered_differently_still_match(self):
        # MuseScore 4 kan paginanummers in .mpos en .spos anders tellen: koppelen op volgorde en plek
        M = full([(1000, 5000, 3000, 1), (4000, 5000, 4000, 1)])
        S = mpos([(1900, 5000, 0, 2), (4300, 5000, 0, 2)])
        p = CP.plan(mscx(2, count_in=(1,)), mpos(M), S, {1: (1, "3×")}, "rechts")
        self.assertIn(1, p)

    def test_no_positions_gives_none(self):
        self.assertIsNone(CP.plan(mscx(1), "", "", {0: (1, "3×")}, "rechts"))


class RoundingTest(unittest.TestCase):
    def test_segment_height_rounded_differently(self):
        # MuseScore 4: maat op y=110448, noten op y=110447.4 (zelfde regel)
        measures = [(12148.6, 110448.0, 69932.0, 3968.5, 0)]
        segments = [(16770.0, 110447.4, 1290.0, 3968.5, 0)]
        self.assertEqual(CP.first_segments(measures, segments), [16770.0])

    def test_two_bar_repeat_segment_just_before_measure_start(self):
        # MuseScore 4, herhaling over 2 maten: het segment staat 179 eenheden voor het begin van de maat
        measures = [(47655.0, 67152.0, 32126.0, 3968.5, 0), (79781.0, 67152.0, 14945.0, 3968.5, 0),
                    (94726.0, 67152.0, 15858.0, 3968.5, 0)]
        segments = [(48895.0, 67152.0, 2510.0, 3968.5, 0), (72959.0, 67152.0, 1290.0, 3968.5, 0),
                    (79602.0, 67152.0, 2917.0, 3968.5, 0), (94547.0, 67152.0, 0.0, 3968.5, 0)]
        self.assertEqual(CP.first_segments(measures, segments), [48895.0, 79602.0, 94547.0])


if __name__ == "__main__":
    unittest.main()
