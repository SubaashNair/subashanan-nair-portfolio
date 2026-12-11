"""Edits the CV in place: the study entries, the Kaggle claim and a new Qwen3-4B-Tutor project entry.

- Page 2: rewrites the Forecasting Lab, Penang Pulse and LLM Eval Lab entries from the published results, unless the entry
  already has the redesigned CV's wording, which is left as it is.
- Page 1: drops "and Kaggle Top 100 competitor" from the professional summary, one sentence on each of its last two lines.
- Page 2: deletes the Kaggle Competition certification, the last line on the page.
- Page 2: adds a Qwen3-4B-Tutor entry after Documentation MCP Server, copying the look and spacing of the entries above,
  and moves Education and Certifications down by its height.

Each edit finds the CV in any of its known states (the original wording or an earlier run of this tool), and stops with
an error when it finds neither, so running it again on an updated CV is safe and changes nothing.

Run from analysis/:
  uv run python tools/update_cv.py SOURCE.pdf TARGET.pdf --png-dir DIR
SOURCE and TARGET may be the same file. Both pages are rendered to DIR before and after the edits. PyMuPDF is imported
inside main(), and the helpers take it as an argument, so most tests need no PDF.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO_DIR / "apps/web/src/content/results"
PAGE = 1  # zero-based: the projects page
RIGHT_EDGE = 562.0  # widest existing body line ends at 561.8
BODY = {"fontname": "helv", "fontsize": 9.5, "color": (0, 0, 0)}  # LiberationSans is metric-compatible with Helvetica
TECH = {"fontname": "heit", "fontsize": 8.5, "color": (0x55 / 255,) * 3}  # Helvetica-Oblique for the grey tech lines
TECH_INSET = 1.5  # the tech line's box overlaps the heading above it by 0.5 pt
LINE_GAP = 15.0  # baselines further apart than this belong to different entries
FORECAST_BULLET = ("Leakage safe 15 minute traffic forecasting",)
PULSE_BULLET = ("Reproducible study of how evenly clinics", "In progress: a reproducible study", "Road distance from every")
FORECAST_TECH_OLD = "Python, scikit-learn, NumPy, SciPy, Pydantic, UCI dataset 608"
FORECAST_TECH_NEW = "Python, scikit-learn, NumPy, SciPy, PyTorch, Chronos, UCI dataset 608"
PULSE_TECH_OLD = (
    "Python, NumPy, Pydantic, Penang GeoHub, OpenStreetMap, DOSM data, Next.js, React Three Fiber",
    "Python, NumPy, Pydantic, Penang GeoHub, OpenStreetMap, DOSM data, Next.js",
)
PULSE_TECH_NEW = "Python, NumPy, SciPy, NetworkX, rasterio, Shapely, pyosmium, OpenStreetMap, WorldPop, DOSM data, Next.js"
LLM_HEAD = "Tested whether cloud LLMs find Malaysia's latest official figure when open data lags:"
LLM_BULLET = ("Designing a benchmark of a classical baseline", LLM_HEAD)
LLM_TECH_OLD = "Python, LLM APIs, open weight models, bootstrap confidence intervals"
LLM_TECH_NEW = "Python, Ollama Cloud, tool calling, PyMuPDF, bootstrap intervals, data.gov.my, DOSM, BNM, MYNIC"
LLM_LABEL_OLD = "  |  In Progress"
LLM_LABEL_NEW = "  |  LLM Evaluation"
LABEL = {"fontname": "heit", "fontsize": 9.5, "color": (0, 0, 0)}  # the italic label beside an entry's title
# The redesigned CV's wording for the three study entries; an entry that already reads like this is left unchanged.
PULSE_TECH_CURRENT = "Python, NetworkX, rasterio, Shapely, OpenStreetMap, WorldPop, DOSM data, Next.js"
FORECAST_TECH_CURRENT = "Python, scikit-learn, SciPy, PyTorch, Chronos, UCI dataset 608"
LLM_LABEL_CURRENT = "LLM Evaluation"
PULSE_BULLET_CURRENT = ("Reproducible study of how far Penang residents live by road",)
FORECAST_BULLET_CURRENT = ("Leakage safe traffic forecasting benchmark across a",)
LLM_BULLET_CURRENT = ("Tested whether cloud LLMs find Malaysia's latest official figure when open data lags the release:",)

SUMMARY_OLD = (
    "Python, scikit-learn, TensorFlow, Streamlit, Docker and GitHub Actions. DataCamp certified AI Engineer for Data",
    "Scientists and Kaggle Top 100 competitor.",
)
KAGGLE_CLAIM = " and Kaggle Top 100 competitor"
KAGGLE_CERT = "Kaggle Competition"
CERT_ANCHOR = "Google Certified Educator Level 1"  # the certification above the Kaggle one, which stays
QWEN_NAME = "Qwen3-4B-Tutor"
QWEN_LABEL = "Fine Tuned Model (Hugging Face)"
QWEN_TECH = "Python, Unsloth, TRL, PEFT, LoRA, GGUF, Colab"
QWEN_BULLET = (
    "LoRA fine tune of Qwen3-4B-Instruct on 2,500 STEM and maths explanations, published as an adapter and Q4_K_M and Q8_0 "
    "GGUF builds. Held out perplexity fell from 5.71 to 2.49; style fit only, no accuracy benchmark run.",
    "LoRA fine tune of Qwen3-4B-Instruct on 2,500 STEM and maths explanations, published with GGUF builds. "
    "Held out perplexity fell from 5.71 to 2.49; style fit only.",
)
QWEN_LINES = 3  # at most, like the longest project bullets
PATTERN_ENTRY = "Exam Guard, Exam Monitoring App"  # the look and spacing are copied from this entry and the next
LAST_ENTRY = "Documentation MCP Server"  # the new entry goes after this one
BASE14 = {"Helvetica": "helv", "Helvetica-Bold": "hebo", "Helvetica-Oblique": "heit"}  # the CV's fonts share these metrics

Width = Callable[[str], float]


@dataclass(frozen=True)
class Line:
    x: float  # where the text starts, after any bullet
    baseline: float
    top: float
    bottom: float


@dataclass(frozen=True)
class TextLine:
    line: Line
    text: str  # without a leading bullet
    size: float
    bold: bool
    bullet: bool  # starts with a bullet glyph


def change(name: str, percent: float) -> str:
    return f"{'fell' if percent >= 0 else 'rose'} {round(abs(percent))}% with {name}"


HEADLINE_LABEL = re.compile(r"^lower error than persistence for (?P<name>.+) at \d+ minutes\.$")
HEADLINE_INTERVAL = re.compile(r"95% interval (?P<low>\d+) to (?P<high>\d+)%")
CHRONOS_LABEL = re.compile(r"^lower error for Chronos, with no tuning, than (?P<name>.+) at \d+ hours\.$")


def headline_text(results: dict[str, Any], head: str) -> str | None:
    """The wording with the published interval, parsed from keyNumbers. None unless both changes are reductions."""
    short, long = results["keyNumbers"][0], results["keyNumbers"][1]
    label, chronos_label = HEADLINE_LABEL.match(short["label"]), CHRONOS_LABEL.match(long["label"])
    interval = HEADLINE_INTERVAL.search(short["caveat"])
    if not (label and chronos_label and interval):
        return None
    hours = results["horizons"][-1] // 60
    name, rival = label["name"], chronos_label["name"]
    return (
        f"{head} {name[0].upper()}{name[1:]} cut MAE {short['value']} (95% interval {interval['low']} to {interval['high']}%) "
        f"versus persistence at {results['horizons'][0]} minutes; zero-shot Chronos beat {'it' if rival == name else rival} "
        f"by {long['value']} at {hours} hours."
    )


def forecast_text(results: dict[str, Any]) -> tuple[str, ...]:
    """Candidate wordings, preferred first, built only from numbers in the results file."""
    first = {m["id"]: m["mae"][0] for m in results["models"]}
    cut = {k: 100 * (1 - first[k] / first["persistence"]) for k in ("gb", "mlp", "chronos")}
    minutes = results["horizons"][0]
    sensors = results["keyNumbers"][2]["value"]
    head = f"Leakage safe {minutes} minute traffic forecasting benchmark across a {sensors} sensor network."
    full = (
        f"{head} At {minutes} minutes versus persistence, MAE {change('gradient boosting', cut['gb'])}, "
        f"{change('a spatial MLP', cut['mlp'])} and {change('zero-shot Chronos', cut['chronos'])}."
    )
    short = f"{head} At {minutes} minutes, MAE {change('gradient boosting', cut['gb'])} versus persistence."
    preferred = headline_text(results, head)
    return (full, short) if preferred is None else (preferred, full, short)


PULSE_LABEL = re.compile(r"^of (?P<district>.+) residents live more than 3 km by road from a public clinic\.$")


def pulse_text(results: dict[str, Any]) -> tuple[str, ...]:
    """Candidate wordings, preferred first, built only from the key numbers in the results file. All start with PULSE_BULLET[-1]."""
    far, count, transit = results["keyNumbers"]
    label = PULSE_LABEL.match(far["label"])
    if label is None:
        raise SystemExit(f"Unexpected Penang Pulse key number label: {far['label']!r}")
    claim = f"{far['value']} of {label['district']} residents live over 3 km from a clinic"
    return (
        f"Road distance from every populated 100 m cell in Penang to the nearest of {count['value']} public clinics, schools and bus stops. "
        f"{claim[0].upper()}{claim[1:]}; {transit['value']} of all residents live within 1 km of a bus stop.",
        f"Road distance from every populated 100 m cell in Penang to the nearest public clinic, school and bus stop; {claim}.",
        f"Road distance from every populated cell in Penang to the nearest clinic, school and bus stop; {claim}.",
    )


LLM_COUNT = re.compile(r"^statistics, asked 4 ways each: (?P<questions>[\d,]+) questions verified")


def llm_text(results: dict[str, Any]) -> tuple[str, ...]:
    """Candidate wordings, preferred first, built only from the results file. All start with LLM_HEAD."""
    stale = next(t for t in results["tasks"] if t["id"] == "stale-tools")["rows"]
    clouds = [r for r in stale if r["role"] == "cloud"]
    best, base = max(clouds, key=lambda r: r["score"]), next(r for r in stale if r["role"] == "baseline")
    count = LLM_COUNT.match(results["keyNumbers"][2]["label"])
    if count is None:
        raise SystemExit(f"Unexpected LLM Eval Lab key number label: {results['keyNumbers'][2]['label']!r}")
    statistics, questions = results["keyNumbers"][2]["value"], count["questions"]
    claim = f"with tools, {best['model']} gave the latest figure on {best['score']}% of out-of-date questions, versus {base['score']}% for the open data alone."
    return (
        f"{LLM_HEAD} {statistics} DOSM, BNM and MYNIC statistics, {questions} verified questions; {claim}",
        f"{LLM_HEAD} {claim}",
        f"{LLM_HEAD} with tools, {best['model']} was right on {best['score']}% of out-of-date questions.",
    )


def wrap(text: str, width: Width, limits: list[float]) -> list[str] | None:
    """Greedy word wrap into at most len(limits) lines, line i no wider than limits[i]. None when it does not fit."""
    lines: list[str] = []
    for word in text.split():
        if lines and width(f"{lines[-1]} {word}") <= limits[len(lines) - 1]:
            lines[-1] = f"{lines[-1]} {word}"
        elif len(lines) < len(limits) and width(word) <= limits[len(lines)]:
            lines.append(word)
        else:
            return None
    return lines


def choose(candidates: tuple[str, ...], width: Width, limits: list[float]) -> list[str]:
    for text in candidates:
        lines = wrap(text, width, limits)
        if lines is not None:
            return lines
    raise SystemExit(f"No wording fits in {len(limits)} lines; shorten the candidates: {candidates[-1]!r}")


def text_lines(page: Any) -> list[TextLine]:
    """Every text line on the page in reading order, with any leading bullet glyph removed. A bullet on its own is skipped."""
    found = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            chars = [c for span in line["spans"] for c in span["chars"]]
            lead = next((i for i, c in enumerate(chars) if c["c"] not in "• "), len(chars))
            if lead == len(chars):
                continue
            span = line["spans"][0]
            at = Line(x=chars[lead]["bbox"][0], baseline=span["origin"][1], top=line["bbox"][1], bottom=line["bbox"][3])
            text = "".join(c["c"] for c in chars[lead:])
            found.append(TextLine(at, text, round(span["size"], 1), "Bold" in span["font"], chars[0]["c"] == "•"))
    return sorted(found, key=lambda t: (t.line.baseline, t.line.x))


def bullet_lines(page: Any, starts: tuple[str, ...]) -> list[Line]:
    """The line starting with one of `starts`, then its continuation lines: same size, no bullet, not bold, close below."""
    lines = text_lines(page)
    first = next((i for i, t in enumerate(lines) if t.text.startswith(starts)), None)
    if first is None:
        raise SystemExit(f"No line starts with any of {starts}")
    found = [lines[first]]
    for t in lines[first + 1 :]:
        if t.size != found[0].size or t.bold or t.bullet or t.line.baseline - found[-1].line.baseline > LINE_GAP:
            break
        found.append(t)
    return [t.line for t in found]


def replace_bullet(page: Any, starts: tuple[str, ...], candidates: tuple[str, ...], fitz: Any, current: tuple[str, ...] = ()) -> None:
    """Rewrite the bullet starting with one of `starts`. One that starts with one of `current` already is left as it is."""
    if current and any(t.text.startswith(current) for t in text_lines(page)):
        return
    targets = bullet_lines(page, starts)
    width = lambda s: fitz.get_text_length(s, fontname=BODY["fontname"], fontsize=BODY["fontsize"])  # noqa: E731
    text = choose(candidates, width, [RIGHT_EDGE - line.x for line in targets])
    for line in targets:
        page.add_redact_annot(fitz.Rect(line.x + 0.2, line.top + 0.5, RIGHT_EDGE + 1, line.bottom - 0.5), fill=(1, 1, 1))
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    for line, words in zip(targets, text, strict=False):
        page.insert_text((line.x, line.baseline), words, **BODY)


def replace_tech_line(page: Any, old: tuple[str, ...], new: str, fitz: Any, style: dict[str, Any] = TECH, current: tuple[str, ...] = ()) -> None:
    """Swap the one span that reads any of `old` for `new`: a grey tech line unless another style is given.

    A span that already reads `new` (an earlier run) or one of `current` (the redesigned CV) is left as it is."""
    known = (*old, new, *current)
    spans = [s for s in page_spans(page) if s["text"] in known]
    if len(spans) != 1:
        raise SystemExit(f"Expected one span reading one of {known}, found {len(spans)}")
    span = spans[0]
    if span["text"] in (new, *current):
        return
    end = span["origin"][0] + fitz.get_text_length(new, fontname=style["fontname"], fontsize=style["fontsize"])
    if end > RIGHT_EDGE:
        raise SystemExit(f"{new!r} ends at x = {end:.1f}, past {RIGHT_EDGE}")
    x0, y0, x1, y1 = span["bbox"]
    page.add_redact_annot(fitz.Rect(x0, y0 + TECH_INSET, x1, y1), fill=(1, 1, 1))  # clear of the heading's descenders above
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    page.insert_text(span["origin"], new, **style)


def page_spans(page: Any) -> list[dict[str, Any]]:
    return [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", []) for s in line["spans"]]


def only(spans: list[dict[str, Any]], text: str) -> dict[str, Any]:
    found = [s for s in spans if s["text"] == text]
    if len(found) != 1:
        raise SystemExit(f"Expected one span reading {text!r}, found {len(found)}")
    return found[0]


def at_baseline(spans: list[dict[str, Any]], baseline: float) -> list[dict[str, Any]]:
    """The spans on one line, left to right."""
    return sorted((s for s in spans if abs(s["origin"][1] - baseline) < 0.5), key=lambda s: s["origin"][0])


def style_of(span: dict[str, Any]) -> dict[str, Any]:
    c = span["color"]
    return {"font": span["font"], "fontsize": span["size"], "color": tuple(((c >> shift) & 0xFF) / 255 for shift in (16, 8, 0))}


def text_width(text: str, style: dict[str, Any], fitz: Any) -> float:
    return fitz.get_text_length(text, fontname=BASE14[style["font"]], fontsize=style["fontsize"])


def font_for(page: Any, font: str, text: str, fitz: Any) -> str:
    """The page's own embedded subset of `font` when it has every glyph in `text`, else the base-14 font with the same metrics."""
    for xref, _ext, _kind, basefont, ref, *_ in page.get_fonts():
        if basefont.split("+")[-1] == font and all(fitz.Font(fontbuffer=page.parent.extract_font(xref)[3]).has_glyph(ord(c)) for c in text):
            return ref
    if font not in BASE14 or any(ord(c) > 0xFF for c in text):  # base-14 fonts here encode only Latin-1, so a bullet would come out as a dot
        raise SystemExit(f"No font on the page can show {text!r} in {font}")
    return BASE14[font]


def insert_span(page: Any, origin: tuple[float, float], text: str, style: dict[str, Any], fitz: Any) -> None:
    page.insert_text(origin, text, fontname=font_for(page, style["font"], text, fitz), fontsize=style["fontsize"], color=style["color"])


def summary_text(lines: tuple[str, str]) -> tuple[str, str]:
    """The two summary lines without the Kaggle claim, one sentence each."""
    text = " ".join(lines)
    if KAGGLE_CLAIM not in text:
        raise SystemExit(f"The summary does not mention {KAGGLE_CLAIM.strip()!r}: {text!r}")
    first, rest = text.replace(KAGGLE_CLAIM, "").split(". ", 1)
    return f"{first}.", rest


SUMMARY_NEW = summary_text(SUMMARY_OLD)


def rewrite_summary(page: Any, fitz: Any) -> None:
    """Rewrite the summary's last two lines without the Kaggle claim, at the same place and in the same style."""
    spans = page_spans(page)
    if all(any(s["text"] == text for s in spans) for text in SUMMARY_NEW):
        return
    old = [only(spans, text) for text in SUMMARY_OLD]
    for span in old:
        page.add_redact_annot(fitz.Rect(span["bbox"]), fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    for span, text in zip(old, SUMMARY_NEW, strict=True):
        insert_span(page, span["origin"], text, style_of(span), fitz)


def span_lines(spans: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The spans grouped into lines by baseline, top to bottom, each line left to right."""
    lines: list[list[dict[str, Any]]] = []
    for span in sorted(spans, key=lambda s: s["origin"][1]):
        if lines and span["origin"][1] - lines[-1][0]["origin"][1] < 0.5:
            lines[-1].append(span)
        else:
            lines.append([span])
    return [sorted(line, key=lambda s: s["origin"][0]) for line in lines]


def line_text(line: list[dict[str, Any]]) -> str:
    """A line's text, its spans joined, with runs of whitespace (no-break spaces included) as one space."""
    return " ".join("".join(s["text"] for s in line).split())


def squeezed(text: str) -> str:
    """Text without any whitespace, for a match that holds when a PDF spaces words by position rather than a space."""
    return "".join(text.split())


def delete_last_line(page: Any, starts: str, anchor: str, fitz: Any) -> None:
    """Delete the page's last line, whose text starts with `starts` however it is split into spans. `anchor` must be on another line."""
    lines = span_lines(page_spans(page))
    hits = [i for i, line in enumerate(lines) if squeezed(line_text(line)).startswith(squeezed(starts))]
    if sum(anchor in line_text(line) for i, line in enumerate(lines) if i not in hits) != 1:
        raise SystemExit(f"Expected one line with {anchor!r}, apart from any starting with {starts!r}")
    if not hits:
        return
    if hits != [len(lines) - 1]:
        raise SystemExit(f"{starts!r} is not the last line on the page, or not the only one")
    for span in lines[-1]:
        page.add_redact_annot(fitz.Rect(span["bbox"]), fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    if any(squeezed(starts) in squeezed(line_text(line)) for line in span_lines(page_spans(page))):
        raise SystemExit(f"{starts!r} is still on the page after deleting its line")


@dataclass(frozen=True)
class Spacing:
    tech: float  # heading baseline to tech line baseline
    bullet: float  # tech line to the first bullet line
    pitch: float  # from one bullet line to the next
    after: float  # last bullet line to the next entry's heading

    def height(self, lines: int) -> float:
        """From one heading to the next for an entry with a bullet of `lines` lines."""
        return self.tech + self.bullet + (lines - 1) * self.pitch + self.after


def entry(lines: list[TextLine], name: str) -> tuple[list[TextLine], TextLine | None]:
    """One line per baseline of the entry headed `name` (heading, tech line, bullet lines), and the line after it."""
    start = next((i for i, t in enumerate(lines) if t.bold and t.text.startswith(name)), None)
    if start is None:
        raise SystemExit(f"No entry headed {name!r}")
    found = [lines[start]]
    for t in lines[start + 1 :]:
        if t.line.baseline - found[-1].line.baseline < 0.5:
            continue  # the rest of a line already found
        if t.bold:
            return found, t
        found.append(t)
    return found, None


def spacing(first: list[float], second: list[float]) -> Spacing:
    """The spacing of two consecutive entries, from their baselines: heading, tech line and two or more bullet lines."""
    gaps = [(round(e[1] - e[0], 2), round(e[2] - e[1], 2), round(e[3] - e[2], 2)) for e in (first, second)]
    if gaps[0] != gaps[1]:
        raise SystemExit(f"The two entries are spaced differently: {gaps}")
    return Spacing(*gaps[0], after=round(second[0] - first[-1], 2))


def shift_down(page: Any, top: float, by: float, fitz: Any) -> None:
    """Move everything below `top` down by `by`, keeping the original fonts and rules: a copy of that region is placed back."""
    width, height = page.rect.width, page.rect.height
    copy = fitz.open()
    copy.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
    copy[0].add_redact_annot(fitz.Rect(0, 0, width, top), fill=False)  # so the copy holds no second copy of the text above
    copy[0].apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    page.add_redact_annot(fitz.Rect(0, top, width, height), fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    page.show_pdf_page(fitz.Rect(0, top + by, width, height), copy, 0, clip=fitz.Rect(0, top, width, height - by))
    copy.close()


def qwen_parts(page: Any) -> dict[str, bool]:
    """Which parts of the Qwen3-4B-Tutor entry are on the page: the heading with its label, the tech line and the bullet."""
    lines = [line_text(line) for line in span_lines(page_spans(page))]
    text = " ".join(lines)  # the bullet wraps at spaces, so its lines rejoin with one
    return {
        "heading": any(t.startswith(QWEN_NAME) and t.endswith(QWEN_LABEL) for t in lines),
        "tech line": QWEN_TECH in lines,
        "bullet": any(" ".join(b.split()) in text for b in QWEN_BULLET),
    }


def add_entry(page: Any, fitz: Any) -> None:
    """Add the Qwen3-4B-Tutor entry after LAST_ENTRY, in PATTERN_ENTRY's look, moving the sections below it down.

    A page with the whole entry (an earlier run) is left as it is; one with only some of it stops with an error."""
    found = qwen_parts(page)
    if all(found.values()):
        return
    if any(found.values()):
        have, lack = ([part for part, ok in found.items() if ok is want] for want in (True, False))
        raise SystemExit(
            f"The page has only part of the {QWEN_NAME} entry (found the {', '.join(have)}; missing the {', '.join(lack)}). "
            "Start again from a CV without it, or finish it by hand."
        )
    lines = text_lines(page)
    pattern, _ = entry(lines, PATTERN_ENTRY)
    last, below = entry(lines, LAST_ENTRY)
    if below is None:
        raise SystemExit(f"Nothing follows {LAST_ENTRY!r}")
    space = spacing([t.line.baseline for t in pattern], [t.line.baseline for t in last])
    spans = page_spans(page)
    name, sep, label = heading = at_baseline(spans, pattern[0].line.baseline)
    if len(heading) != 3:
        raise SystemExit(f"Expected {PATTERN_ENTRY!r} to have a name, separator and label, found {len(heading)} spans")
    tech = at_baseline(spans, pattern[1].line.baseline)[0]
    dot, body = at_baseline(spans, pattern[2].line.baseline)[:2]
    body_style = style_of(body)
    text = choose(QWEN_BULLET, lambda s: text_width(s, body_style, fitz), [RIGHT_EDGE - body["origin"][0]] * QWEN_LINES)
    by = space.height(len(text))
    lowest = max(b[3] for b in [*(s["bbox"] for s in spans), *(d["rect"] for d in page.get_drawings())])
    if lowest + by > page.rect.height - lines[0].line.top:  # keep a bottom margin as deep as the page's top one
        raise SystemExit(f"Moving the page down by {by} would run off it")
    shift_down(page, (last[-1].line.bottom + below.line.top) / 2, by, fitz)

    top = last[-1].line.baseline + space.after
    x = name["origin"][0]
    insert_span(page, (x, top), QWEN_NAME, style_of(name), fitz)
    x += text_width(QWEN_NAME, style_of(name), fitz)
    insert_span(page, (x, top), sep["text"], style_of(sep), fitz)
    insert_span(page, (x + label["origin"][0] - sep["origin"][0], top), QWEN_LABEL, style_of(label), fitz)
    insert_span(page, (tech["origin"][0], top + space.tech), QWEN_TECH, style_of(tech), fitz)
    first = top + space.tech + space.bullet
    insert_span(page, (dot["origin"][0], first), dot["text"], style_of(dot), fitz)
    for i, words in enumerate(text):
        insert_span(page, (body["origin"][0], first + i * space.pitch), words, body_style, fitz)


def render(doc: Any, directory: Path, prefix: str) -> None:
    """Every page as PREFIX-p1.png, PREFIX-p2.png and so on."""
    directory.mkdir(parents=True, exist_ok=True)
    for page in doc:
        page.get_pixmap(dpi=110).save(directory / f"{prefix}-p{page.number + 1}.png")


def main(argv: list[str] | None = None) -> None:
    import fitz  # PyMuPDF

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--png-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    forecast = json.loads((RESULTS_DIR / "forecasting-lab.json").read_text())
    pulse = json.loads((RESULTS_DIR / "penang-pulse.json").read_text())
    llm = json.loads((RESULTS_DIR / "llm-eval-lab.json").read_text())
    doc = fitz.open(args.source)
    render(doc, args.png_dir, f"{args.target.stem}-before")
    page = doc[PAGE]
    pulse_tech = (*PULSE_TECH_OLD, PULSE_TECH_NEW, PULSE_TECH_CURRENT)
    pulse_page = next((p for p in doc if any(s["text"] in pulse_tech for s in page_spans(p))), page)  # page 1 in the redesign
    replace_tech_line(pulse_page, PULSE_TECH_OLD, PULSE_TECH_NEW, fitz, current=(PULSE_TECH_CURRENT,))
    replace_tech_line(page, (FORECAST_TECH_OLD,), FORECAST_TECH_NEW, fitz, current=(FORECAST_TECH_CURRENT,))
    replace_bullet(pulse_page, PULSE_BULLET, pulse_text(pulse), fitz, PULSE_BULLET_CURRENT)
    replace_bullet(page, FORECAST_BULLET, forecast_text(forecast), fitz, FORECAST_BULLET_CURRENT)
    replace_tech_line(page, (LLM_LABEL_OLD,), LLM_LABEL_NEW, fitz, LABEL, current=(LLM_LABEL_CURRENT,))
    replace_tech_line(page, (LLM_TECH_OLD,), LLM_TECH_NEW, fitz)
    replace_bullet(page, LLM_BULLET, llm_text(llm), fitz, LLM_BULLET_CURRENT)
    rewrite_summary(doc[0], fitz)
    delete_last_line(page, KAGGLE_CERT, CERT_ANCHOR, fitz)
    add_entry(page, fitz)
    render(doc, args.png_dir, f"{args.target.stem}-after")
    args.target.parent.mkdir(parents=True, exist_ok=True)
    scratch = args.target.with_suffix(".tmp.pdf")
    doc.save(scratch, garbage=4, deflate=True)  # 4 merges the fonts the moved region brings back in with the originals
    doc.close()
    os.replace(scratch, args.target)
    print(f"wrote {args.target}")


if __name__ == "__main__":
    main()
