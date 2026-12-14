#!/usr/bin/env python3
"""Lint an implementation prompt for vagueness, placeholders, missing sections, broken URLs
and failing pairs in its "Text on surfaces" contrast table (see contrast.py).

Usage:
    python3 lint_prompt.py prompt.md [--check-urls]

Exit code 1 when there are errors (placeholders, broken URLs, contrast pairs below WCAG), 0 otherwise.
Warnings (vague words, named easings, missing sections) are printed but do not fail.
Standard library only.
"""
import argparse
import re
import sys
import urllib.error
import urllib.request

from contrast import check_table

# Words that never carry a measurement: flagged everywhere outside the intro paragraph.
ALWAYS_VAGUE = [
    "modern", "clean", "sleek", "nice", "premium", "elegant", "beautiful", "stunning",
    "slick", "polished", "fancy", "cool", "various", "appropriate", "etc",
]
# Words that are fine when the same line pins them down with a number.
SOFT_VAGUE = ["smooth", "smoothly", "subtle", "subtly", "slightly", "a bit", "soft", "gentle"]
PLACEHOLDER = re.compile(r"\b(TBD|TODO|FIXME|lorem ipsum|placeholder text|xxx+)\b|\{\{.*?\}\}|\[(insert|your|add)[^\]]*\]", re.I)
NAMED_EASING = re.compile(r"\b(ease|ease-in|ease-out|ease-in-out)\b(?![-\w])", re.I)
URL = re.compile(r"https?://[^\s)>\]|\"'`]+")
REQUIRED = {
    "assets": r"asset",
    "fonts": r"font",
    "responsive / mobile": r"responsive|mobile|breakpoint",
    "reduced motion": r"reduced motion|prefers-reduced-motion|accessibility",
    "acceptance checklist": r"acceptance|checklist",
}


def intro_range(lines):
    """Line indexes of the first paragraph after the title: vibe words are allowed there."""
    start = None
    for i, line in enumerate(lines):
        if start is None:
            if line.startswith("# "):
                start = i + 1
            continue
        if line.startswith("#"):
            return range(start, i)
    return range(0)


def check_url(url):
    req_headers = {"User-Agent": "Mozilla/5.0 (prompt-linter)"}
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers=req_headers)
            with urllib.request.urlopen(req, timeout=12) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (403, 405, 501):
                continue
            return e.code
        except Exception as e:  # noqa: BLE001
            if method == "HEAD":
                continue
            return f"error: {e.__class__.__name__}"
    return "error"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--check-urls", action="store_true")
    args = ap.parse_args()

    text = open(args.file, encoding="utf-8").read()
    lines = text.splitlines()
    intro = intro_range(lines)
    errors, warnings = [], []

    in_code = False
    for i, line in enumerate(lines):
        n = i + 1
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if PLACEHOLDER.search(re.sub(r"`[^`]*`", "", line)):  # JSX {{ }} inside inline code is not a placeholder
            errors.append(f"L{n}: placeholder left in prompt: {line.strip()[:100]}")
        if in_code or i in intro:
            continue
        low = line.lower()
        has_number = bool(re.search(r"\d", line))
        for w in ALWAYS_VAGUE:
            if re.search(rf"\b{re.escape(w)}\b", low):
                warnings.append(f"L{n}: vague word '{w}' (say it with numbers): {line.strip()[:100]}")
        for w in SOFT_VAGUE:
            if re.search(rf"\b{re.escape(w)}\b", low) and not has_number:
                warnings.append(f"L{n}: vague word '{w}' without a number: {line.strip()[:100]}")
        if NAMED_EASING.search(line) and "cubic-bezier" not in low and re.search(r"\d\s*(ms|s)\b", low):
            warnings.append(f"L{n}: named easing next to a duration; prefer cubic-bezier(): {line.strip()[:100]}")

    headings = " ".join(l.lower() for l in lines if l.startswith("#"))
    for name, pat in REQUIRED.items():
        if not re.search(pat, headings):
            warnings.append(f"missing section: {name}")

    rows, problems = check_table(text)
    if rows is None:
        warnings.append("missing 'Text on surfaces' table (every text colour x every surface it sits on)")
    else:
        errors += [f"contrast: {p}" for p in problems]

    if args.check_urls:
        urls = sorted({u.rstrip(".,;:") for u in URL.findall(text)})
        urls = [u for u in urls if not u.endswith("=")]  # URL-building prefixes, not real links
        for u in urls:
            status = check_url(u)
            if not (isinstance(status, int) and 200 <= status < 400):
                errors.append(f"URL not reachable ({status}): {u}")
        print(f"checked {len(urls)} URL(s)")

    for e in errors:
        print("ERROR  ", e)
    for w in warnings:
        print("WARN   ", w)
    print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
