#!/usr/bin/env python3
"""WCAG contrast of colour tokens: one text colour against the surfaces it sits on, or the
"Text on surfaces" table of a prompt.

Usage:
    python3 contrast.py '#8C6A55' '#EADBC8' '#F6EDE3' [--large]   # text colour, then each surface
    python3 contrast.py --table prompt.md                         # check the prompt's table

Required ratio: 4.5:1, or 3:1 for large text (>= 24px, or >= 18.66px at weight 700+).
A text colour may carry alpha (#RRGGBBAA); it is blended over the surface first.

The table is the first Markdown table after a heading that contains "Text on surfaces". In each row
the first hex is the text colour and the second the surface colour; a "Required" column gives the
needed ratio (default 4.5) and a "Ratio" column the ratio the prompt states (checked to +-0.05).
Rows without two hex colours (e.g. text over the 3D scene) are skipped: those are measured in the
viewer (assets/viewer_template.html) and on the built site (check_text_backdrop.mjs).
Exit code 1 if any pair fails or a stated ratio is wrong. Standard library only.
"""
import re
import sys

HEX = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def rgba(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)], a


def lum(rgb):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(text, surface):
    (t, a), (s, _) = rgba(text), rgba(surface)
    t = [tv * a + sv * (1 - a) for tv, sv in zip(t, s)]
    hi, lo = sorted((lum(t), lum(s)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def check_table(md):
    """Return (rows, problems) for the "Text on surfaces" table; rows = [(label, text, surface, need, got)]."""
    lines = md.splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("#") and "text on surfaces" in l.lower()), None)
    if start is None:
        return None, ["no 'Text on surfaces' table"]
    body = []
    for l in lines[start + 1:]:
        if l.startswith("#"):
            break
        if l.strip().startswith("|"):
            body.append([c.strip() for c in l.strip().strip("|").split("|")])
        elif body:
            break
    if len(body) < 3:
        return [], ["'Text on surfaces' table has no rows"]
    head = [h.lower() for h in body[0]]
    col = lambda name: next((i for i, h in enumerate(head) if name in h), None)
    c_need, c_ratio = col("required"), col("ratio")
    rows, problems = [], []
    for cells in body[2:]:
        hexes = HEX.findall(" | ".join(cells))
        if len(hexes) < 2:
            continue
        num = lambda c: float(m.group()) if c is not None and c < len(cells) and (m := re.search(r"\d+(\.\d+)?", cells[c])) else None
        need = num(c_need) or 4.5
        got = ratio(hexes[0], hexes[1])
        label = cells[0]
        rows.append((label, hexes[0], hexes[1], need, got))
        if got < need:
            problems.append(f"{label}: {hexes[0]} on {hexes[1]} is {got:.2f}:1, needs {need}:1")
        stated = num(c_ratio)
        if stated is not None and abs(stated - got) > 0.05:
            problems.append(f"{label}: table says {stated}:1 but {hexes[0]} on {hexes[1]} is {got:.2f}:1")
    return rows, problems


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(2)
    if args[0] == "--table":
        rows, problems = check_table(open(args[1], encoding="utf-8").read())
        for label, t, s, need, got in rows or []:
            print(f"{'ok  ' if got >= need else 'FAIL'}  {got:5.2f}:1 (need {need})  {t} on {s}  {label}")
    else:
        need = 3.0 if "--large" in args else 4.5
        cols = [a for a in args if a.startswith("#")]
        problems = []
        for s in cols[1:]:
            got = ratio(cols[0], s)
            print(f"{'ok  ' if got >= need else 'FAIL'}  {got:5.2f}:1 (need {need})  {cols[0]} on {s}")
            if got < need:
                problems.append(s)
    for p in problems if args[0] == "--table" else []:
        print("ERROR ", p)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
