"""'N×'-tellers bij de %-tekens netjes plaatsen: kaarsrecht boven het %-teken, of strak ernaast (rechts of links).

Werkwijze (zonder te gokken uit een tekening):
  1. MuseScore maakt de opmaak en geeft de posities van alle maten (.mpos) en van alle notensegmenten (.spos).
  2. Het %-teken staat bij MuseScore altijd midden in de maat: tussen het begin van de maat (of na sleutel/
     maatsoort aan het begin van een regel) en de maatstreep. Een 2- of 4-maats-% staat op de maatstreep in het
     midden van de groep. Zo rekent MuseScore het zelf ook (Measure::layoutMeasureElements).
  3. De teller hangt aan het eerste segment van de maat; zijn offset is dus (doel − segment) in spatiums.
     Hij wordt UITGELIJND op het doel (midden / links / rechts), zodat zijn breedte niet geschat hoeft te worden.
  4. Past een teller niet naast het %-teken, dan krijgt alleen die maat precies genoeg extra breedte en wordt
     er opnieuw gemeten. Past hij dan nog niet: kaarsrecht erboven.
"""
import json
import re
import xml.etree.ElementTree as ET

GLYPH_HALF = 1.45        # halve breedte van het %-teken (repeat1Bar), in spatiums
GAP = 0.35               # ruimte tussen %-teken en teller
EDGE = 0.35              # minimaal vrij van de maatstreep
LEAD = 1.0               # ruimte tussen sleutel/maatsoort en de eerste noot aan het begin van een regel
Y_INSIDE = 2.55          # basislijn in de balk (spatiums onder de bovenste lijn): cijfers rond de middelste lijn
Y_ABOVE = -1.0           # basislijn boven de balk

STYLE = ('<autoplace>0</autoplace><align>{align},baseline</align><offset x="{x}" y="{y}"/>'
         '<frameType>1</frameType><frameWidth>0</frameWidth><framePadding>0.15</framePadding>'
         '<frameFgColor r="255" g="255" b="255" a="0"/><frameBgColor r="255" g="255" b="255" a="255"/>')

COUNT_RE = re.compile(r"(<StaffText(?: [^>]*)?>)((?:(?!</StaffText>).)*?)"
                      r"(<text>(?:<[^>]+>)*\s*(\d+)\s*(?:×|&#215;|&#xd7;|&times;|x)\s*(?:<[^>]+>)*</text>)", re.S | re.I)
_REMOVE = re.compile(r"\s*<(autoplace|offset|frameType|frameWidth|framePadding|frameRound|frameFgColor|frameBgColor|placement|align)"
                     r"\b[^>]*?(?:/>|>[^<]*</\1>)")
MEASURE_RE = re.compile(r"<Measure(?: [^>]*)?>.*?</Measure>", re.S)


def style_count(body, x, y, align):
    """De (eerste) teller in een maat de gegeven plek geven."""
    def sub(m):
        return m.group(1) + _REMOVE.sub("", m.group(2)) + STYLE.format(align=align, x=round(x, 2), y=y) + m.group(3)
    return COUNT_RE.subn(sub, body, count=1)


def edit_measures(text, fn):
    """fn(index, maattekst) -> nieuwe maattekst, voor elke maat van de eerste notenbalk.
    Samenvattingsmaten van een rustgroep (<multiMeasureRest>) tellen niet mee (zoals bij MuseScore zelf)."""
    try:
        start = text.index('<Staff id="1">', text.index("</Part>"))
        end = text.index("</Staff>", start)
    except ValueError:
        return text
    idx = [-1]

    def repl(m):
        body = m.group(0)
        if "<multiMeasureRest>" in body:
            return body
        idx[0] += 1
        return fn(idx[0], body)
    return text[:start] + MEASURE_RE.sub(repl, text[start:end]) + text[end:]


def display_map(mscx):
    """Maatnummer in het bestand -> maatnummer zoals getekend (.mpos). Een rustgroep ('4 maten rust') staat in het
    bestand als echte maten plus een samenvattingsmaat (<multiMeasureRest>N) direct na de eerste; getekend is
    de hele groep één maat."""
    out, d, covered = [], 0, 0
    try:
        start = mscx.index('<Staff id="1">', mscx.index("</Part>"))
        end = mscx.index("</Staff>", start)
    except ValueError:
        return None
    for m in MEASURE_RE.finditer(mscx, start, end):
        mm = re.search(r"<multiMeasureRest>(\d+)</multiMeasureRest>", m.group(0))
        if mm:
            covered = max(0, int(mm.group(1)) - 1)     # de eerste echte maat is al geteld
            continue
        if covered:
            covered -= 1
            out.append(d - 1)
        else:
            out.append(d)
            d += 1
    return out


def parse_positions(text):
    """.mpos/.spos → [(x, y, sx, sy, page)] in volgorde."""
    out = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return out
    for el in root.iter("element"):
        try:
            out.append((float(el.get("x", 0)), float(el.get("y", 0)), float(el.get("sx", 0)), float(el.get("sy", 0)),
                        int(float(el.get("page", 0)))))
        except ValueError:
            continue
    return out


def first_segments(measures, segments, look_ahead=64):
    """Per maat het eerste notensegment (x). Beide lijsten staan in de volgorde van het stuk; een segment hoort
    bij een maat als het op dezelfde hoogte en binnen de maat ligt. Het paginanummer wordt NIET gebruikt:
    MuseScore 4 telt dat in .mpos en .spos niet altijd hetzelfde."""
    out, j = [], 0
    for (mx, my, msx, msy, _mp) in measures:
        found = None
        tol = max(2.0, 0.05 * msy)     # MuseScore 4 rondt de hoogte van maat en segment net anders af
        for k in range(j, min(len(segments), j + look_ahead)):
            sx_, sy_ = segments[k][0], segments[k][1]
            if abs(sy_ - my) < tol and mx - 1 <= sx_ <= mx + msx + 1:
                found = sx_
                j = k + 1
                break
        out.append(found)
    return out


def spatium_mm(mscx):
    m = re.search(r"<Spatium>([\d.]+)</Spatium>", mscx)
    return float(m.group(1)) if m else 1.75


UNIT_CANDIDATES = (3600.0, 1200.0, 600.0, 300.0, 144.0, 100.0, 96.0, 72.0)   # eenheden per inch in .mpos/.spos


def units_per_spatium(measures, sp_mm):
    """Hoeveel .mpos-eenheden één spatium is. NIET uit de hoogte van een maat halen: dat is de hoogte van de hele
    regel (bij MuseScore 4 meer dan de notenbalk). Wel: de spatium in mm uit het bestand, en de eenheid per inch
    waarbij de breedste regel een echte paginabreedte heeft (A4/Letter: 5,5 tot 8,6 inch bedrukbaar)."""
    lines = {}
    for x, y, w, _h, p in measures:
        lo, hi = lines.get((p, round(y)), (x, x + w))
        lines[(p, round(y))] = (min(lo, x), max(hi, x + w))
    widest = max((hi - lo for lo, hi in lines.values()), default=0)
    if widest > 0:
        for dpi in UNIT_CANDIDATES:
            if 5.5 <= widest / dpi <= 8.6:
                return sp_mm / 25.4 * dpi, dpi
    return None, None


def text_width_sp(n_chars, size_pt, sp_mm):
    """Geschatte breedte van de teller (cijfers en ×, cursief) plus het witte kadertje, in spatiums."""
    return (n_chars * 0.55 * size_pt * 0.3528 + 2 * 0.15 * sp_mm) / sp_mm


def plan(mscx, mpos, spos, counts, mode, font_pt=10.0):
    """Bereken per tellermaat: (x-offset, y, uitlijning, extra breedte nodig of 0).
    counts: {maatindex: (eenheid, tekst)}; mode: 'boven', 'rechts' of 'links'."""
    measures, segments = parse_positions(mpos), parse_positions(spos)
    if not measures or not segments:
        return None
    segs = first_segments(measures, segments)
    spmm = spatium_mm(mscx)
    sp_units, dpi = units_per_spatium(measures, spmm)
    dmap = display_map(mscx) or []
    result = {}
    for real, (unit, label) in counts.items():
        idx = dmap[real] if real < len(dmap) else real
        if idx >= len(measures) or segs[idx] is None:
            continue
        mx, my, msx, msy, mp = measures[idx]
        sp = sp_units or ((msy / 4.0) if msy > 0 else 250.0)
        seg = segs[idx]
        first_in_system = not any(p == mp and abs(y - my) < 1 and x < mx - 1 for (x, y, _, _, p) in measures)
        x1 = (seg - LEAD * sp) if first_in_system else mx
        x2 = mx + msx
        center = (x1 + x2) / 2
        if unit and unit > 1 and unit % 2 == 0:      # 2/4-maats-%: op de maatstreep midden in de groep
            def same_line(k):
                return k < len(measures) and abs(measures[k][1] - my) < 1 and measures[k][4] == mp
            mid, last = idx + unit // 2 - 1, idx + unit - 1
            if same_line(mid):
                center = measures[mid][0] + measures[mid][2]
            if same_line(last):
                x2 = measures[last][0] + measures[last][2]
        tw = text_width_sp(len(label), font_pt, spmm) * sp
        need = 0.0
        # MuseScore 4 negeert de uitlijning van een losse tekst: altijd LINKS uitlijnen en zelf uitrekenen
        # waar de tekst moet beginnen (bij 'links' en 'boven' gaat de tekstbreedte eraf).
        if mode == "boven":
            left, y = center - tw / 2, Y_ABOVE
        elif mode == "links":
            left, y = center - (GLYPH_HALF + GAP) * sp - tw, Y_INSIDE
            room = left - (x1 + EDGE * sp)
            if room < 0:
                need = -room
        else:
            left, y = center + (GLYPH_HALF + GAP) * sp, Y_INSIDE
            room = (x2 - EDGE * sp) - (left + tw)
            if room < 0:
                need = -room
        result[real] = {"x": (left - seg) / sp, "y": y, "align": "left", "need": need / sp if need else 0.0,
                       "width": msx / sp, "center": (center - seg) / sp, "tw": tw / sp,
                       "sp": round(sp, 2), "dpi": dpi or 0}
    return result


def above(entry):
    """Terugval: kaarsrecht boven het %-teken."""
    return dict(entry, x=entry["center"] - entry.get("tw", 0) / 2, y=Y_ABOVE, align="left", need=0.0)


def apply(mscx, placements):
    """Plaatsingen toepassen; geeft (nieuwe tekst, aantal geplaatst)."""
    n = [0]

    def fn(i, body):
        p = placements.get(i)
        if not p:
            return body
        body, k = style_count(body, p["x"], p["y"], p["align"])
        n[0] += k
        return body
    return edit_measures(mscx, fn), n[0]


def add_stretch(mscx, stretches):
    """Alleen de maten die het nodig hebben iets breder maken (<stretch>)."""
    def fn(i, body):
        s = stretches.get(i)
        if not s:
            return body
        body = re.sub(r"\s*<stretch>[^<]*</stretch>", "", body)
        return body.replace(">", f">\n          <stretch>{round(s, 2)}</stretch>", 1)
    return edit_measures(mscx, fn)


def debug_report(placements, mode):
    return json.dumps({"mode": mode, "tellers": {str(k): {kk: (round(vv, 2) if isinstance(vv, float) else vv)
                                                          for kk, vv in v.items()} for k, v in placements.items()}},
                      indent=1, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Blokje met tekst erachter ('[Ending] "Herhalen tot ..."'): het blokje blijft een gewone oefenletter (precies
# zoals [A] en [B]); alleen de tekst wordt verschoven, zodat hij direct rechts naast het blokje staat. Onder
# beide komt een onzichtbare 'vloer', zodat MuseScore ze even hoog zet (anders zakt het blokje bij de sleutel
# lager dan de tekst boven de noten).

BOX_PAD = 0.65           # binnenruimte van het kader van een oefenletter (spatiums; gemeten in MuseScore 4)
BOX_LINE = 0.25          # dikte van de kaderlijn
LABEL_GAP = 1.0          # ruimte tussen blokje en tekst
BOX_CENTER_SP = 2.5      # MuseScore 4 centreert het blokje: aan het begin van een regel 2,5 spatium voor de eerste
                         # noot (gemeten in 70 blokjes; een breed blokje steekt dus naar links uit)
TIMESIG_SP = 2.5         # extra als er een maatsoort staat
FLOOR_PT = 2             # lettergrootte van de harde spaties van de vloer
NBSP_EM = 0.25           # breedte van een harde spatie (em)
# SystemText: MuseScore 4 maakt van een tekst met "swing" erin bij het inlezen een swing-tekst
STAFFTEXT_RE = re.compile(r"[ \t]*<(StaffText|SystemText|RehearsalMark)(?: [^>]*)?>(?:(?!</\1>).)*?</\1>\n?", re.S)
CHORDREST_RE = re.compile(r"[ \t]*<(Chord|Rest|MeasureRepeat|RepeatMeasure)\b")


def _plain(block):
    import html
    m = re.search(r"<text>(.*?)</text>", block, re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""


# breedte per teken in em, vet (Edwin, MuseScore 4), gemeten aan echte blokjes
_NARROW, _WIDE = set("iljtfrI1"), set("mwMW")


def bold_width_sp(label, size_pt, sp_mm):
    """Geschatte breedte van vette tekst (de naam in het blokje), in spatiums."""
    em = size_pt * 0.3528 / sp_mm
    w = 0.0
    for ch in label:
        w += (0.3 if ch == " " else 0.4 if ch in _NARROW else 1.05 if ch in _WIDE else
              0.55 if ch.isupper() or ch.isdigit() else 0.62)
    return w * em


def box_width_sp(info, sp_mm):
    return bold_width_sp(info["label"], float(info["block"]), sp_mm) + 2 * (BOX_PAD + BOX_LINE)


def _is_floor(block):
    return "<StaffText" in block and not _plain(block) and ("\u00a0" in block or "&#160;" in block or "&nbsp;" in block)


def floor_text(width_sp, x, sp_mm):
    step = NBSP_EM * FLOOR_PT * 0.3528 / sp_mm
    n = max(1, int(width_sp / step) + 1)
    return (f'<StaffText><autoplace>1</autoplace><offset x="{round(x, 2)}" y="-2"/>'
            f'<text><font size="{FLOOR_PT}"></font>{"&#160;" * n}</text></StaffText>\n')


def style_boxed(body, info, box_x, label_x, sp_mm=1.75):
    """In deze maat: de tekst achter het blokje naar label_x schuiven (spatiums vanaf het eerste segment), een
    vloer eronder leggen en het blokje en de tekst als laatste zetten. Het blokje zelf blijft ongewijzigd."""
    for m in list(STAFFTEXT_RE.finditer(body)):
        if _is_floor(m.group(0)):
            body = body.replace(m.group(0), "", 1)
    found = {}
    for m in STAFFTEXT_RE.finditer(body):
        t, blk = _plain(m.group(0)), m.group(0)
        if t == info["label"] and "label" not in found:
            found["label"] = blk
        elif t == info["text"] and "text" not in found and not blk.lstrip().startswith("<RehearsalMark"):
            found["text"] = blk
    if "text" not in found:
        return body, False
    for blk in found.values():
        body = body.replace(blk, "", 1)
    head = re.match(r"[ \t]*<(StaffText|SystemText)(?: [^>]*)?>", found["text"])
    rest = _REMOVE.sub("", found["text"][head.end():])
    # onzichtbaar kader zo dik als dat van het blokje: dan staat de tekst op dezelfde regel als de naam erin
    lab = head.group(0) + (f'<autoplace>1</autoplace><offset x="{round(label_x, 2)}" y="-2"/>'
                           f'<frameType>1</frameType><frameWidth>0</frameWidth>'
                           f'<framePadding>{BOX_PAD + BOX_LINE}</framePadding>'
                           '<frameFgColor r="0" g="0" b="0" a="0"/><frameBgColor r="255" g="255" b="255" a="0"/>') + rest
    if not lab.endswith("\n"):
        lab += "\n"
    box = found.get("label", "")
    if box and not box.endswith("\n"):
        box += "\n"
    width = (label_x - box_x) + text_width_sp(len(info["text"]), float(info.get("size") or 10), sp_mm) + 0.5
    floor = floor_text(width, box_x - 0.2, sp_mm)
    m = CHORDREST_RE.search(body)
    at = m.start() if m else len(body)
    return body[:at] + floor + lab + box + body[at:], True


def default_box_x(body, width=0.0, first=True):
    """Linkerkant van het blokje (spatiums vanaf de eerste noot): MuseScore 4 centreert het blokje, aan het begin
    van een regel 2,5 spatium voor de eerste noot (plus de maatsoort als die er staat)."""
    center = -(BOX_CENTER_SP + (TIMESIG_SP if "<TimeSig>" in body else 0.0)) if first else 0.0
    return center - width / 2.0


def plan_boxed(mscx, mpos, spos, boxed):
    """Per maat met een blokje+tekst: (linkerkant van het blokje, x van de tekst) in spatiums vanaf het eerste
    segment. Aan het begin van een regel staat het blokje aan het begin van de regel (bij de sleutel), midden in een
    regel boven de eerste noot."""
    measures, segments = parse_positions(mpos), parse_positions(spos)
    if not measures or not segments:
        return None
    segs = first_segments(measures, segments)
    spmm = spatium_mm(mscx)
    sp_units, _ = units_per_spatium(measures, spmm)
    dmap = display_map(mscx) or []
    bodies = {}
    edit_measures(mscx, lambda i, b: bodies.setdefault(i, b))
    out = {}
    for real, info in boxed.items():
        idx = dmap[real] if real < len(dmap) else real
        if idx >= len(measures) or segs[idx] is None:
            continue
        mx, my, _msx, _msy, mp = measures[idx]
        first = not any(p == mp and abs(y - my) < 1 and x < mx - 1 for (x, y, _, _, p) in measures)
        # aan het begin van een regel: vaste afstand voor de eerste noot (de maatpositie van MuseScore 4 telt daar
        # ook de instrumentnaam mee, dus die is hier niet bruikbaar)
        w = box_width_sp(info, spmm)
        bx = default_box_x(bodies.get(real, ""), w, first)
        out[real] = (bx, bx + w + LABEL_GAP)
    return out


def apply_boxed(mscx, placements, boxed):
    n = [0]
    spmm = spatium_mm(mscx)

    def fn(i, body):
        if i not in placements or i not in boxed:
            return body
        body, ok = style_boxed(body, boxed[i], *placements[i], sp_mm=spmm)
        n[0] += ok
        return body
    return edit_measures(mscx, fn), n[0]
