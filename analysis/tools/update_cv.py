"""Edits the CV in place: the study entries, the profile wording and the newer project entries.

- Page 2: rewrites the Forecasting Lab, Penang Pulse and LLM Eval Lab entries from the published results, unless the entry
  already has the redesigned CV's wording, which is left as it is.
- Page 1: rewrites the professional summary from line 5 (dropping the Kaggle Top 100 claim and naming the PyPI libraries
  and the fine tuned model) and four skills rows, moving everything below each down a line for each line it gains. When
  the page has too little room, shorter wordings are used in a fixed order (see PAGE_ONE_STEPS).
- Page 2: deletes the Kaggle Competition certification, the last line on the page, and shortens the master's degree
  label to "Master of Education".
- Page 2: adds the Qwen3-4B-Tutor and Open Source Libraries entries after Documentation MCP Server, then Agent Trio
  if it still fits, copying the look and spacing of the entries above, and moves Education and Certifications down.
  An entry an earlier run added keeps its place; only a tech line it no longer uses (Entry.previous_tech) is rewritten,
  and an entry in an earlier wording (Entry.previous, the "Open Source ML Libraries | PyPI" entry) is rewritten in
  place, heading, label, tech line and bullet, with everything below it moved down a line for each line it gains.
  Only the lines matched as that entry are rewritten, so a note below its bullet stays; a link on its heading moves
  with the heading's words, and any other link over the rewritten text stops the tool before the page changes.
- Every page whose extracted text would not read top to bottom and left to right along each line (inserted and moved
  text is appended to the page's content) is rebuilt as a top to bottom sequence of horizontal bands, each a copy of the page with everything outside
  the band redacted, so `pdftotext -raw` and PyMuPDF read it in visual order. Fonts, rules and links are kept.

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

# The wording below is checked against public sources: Optuna and SHAP, the smartpredict README and PyPI page; GRPO, optimrl
# on PyPI; the fine tuning stack, the noir1112/Qwen3-4B-Tutor model card; MCP servers, simulator_bridge; Gradio and Spaces,
# the noir1112/employee-kpi-predictor and pima-diabetes-mlflow Spaces; MLflow registry and serving, pima-diabetes-mlflow;
# Rust, exam_monitor_swift; Go, exam-monitor-app; Claude Code, Codex and uv, simulator_bridge, agentic-sdlc and this repo.
TEXT_EDGE = 553.5  # where the section rules and the right aligned dates end; new text wraps here
PAGE_FLOOR = 806.0  # no text line may end lower on either page
LINE_PITCH = 12.75  # from one line of a paragraph, bullet or skills row to the next
SUMMARY_HEADING, SKILLS_HEADING, EXPERIENCE_HEADING = "PROFESSIONAL SUMMARY", "SKILLS", "EXPERIENCE"
SUMMARY_LEAD = "Hands on with"  # the end of the summary's line 4, which the rewritten lines follow
SUMMARY_TAIL = (  # from line 5 of the summary, preferred first
    "Python, scikit-learn, PyTorch, TensorFlow, MLflow, Streamlit, Docker and GitHub Actions. Publishes open source ML "
    "libraries on PyPI, including the optimrl GRPO reinforcement learning library, and released a fine tuned tutoring LLM "
    "on Hugging Face. DataCamp certified AI Engineer for Data Scientists.",
    "Python, scikit-learn, PyTorch, TensorFlow, MLflow, Streamlit, Docker and GitHub Actions. Publishes the optimrl GRPO "
    "reinforcement learning library on PyPI. DataCamp certified AI Engineer for Data Scientists.",
)
ML_AI = "ML & AI"
ML_AI_FULL = (
    "scikit-learn, TensorFlow, Keras, PyTorch, XGBoost, LightGBM, CatBoost, Optuna, SHAP, Deep Learning, Reinforcement "
    "Learning (GRPO), LLM applications (Ollama, prompt design, RAG, text to SQL, tool calling, multi agent workflows), "
    "LLM fine tuning (LoRA, QLoRA, Unsloth, TRL, PEFT), GGUF, MCP servers"
)
ML_AI_NEW = (  # preferred first
    ML_AI_FULL,
    ML_AI_FULL.replace(", multi agent workflows", ""),
    ML_AI_FULL.replace(", multi agent workflows", "").replace(", GGUF, MCP servers", ""),
)
WEB_ROW = "Next.js, FastAPI, Node.js, REST API design, PostgreSQL, Supabase, Quarto"
SKILL_ROWS = (  # label, value before, values after (preferred first), top to bottom
    ("Languages", "Python, SQL, R, JavaScript, TypeScript", ("Python, SQL, R, JavaScript, TypeScript, Rust, Go",)),
    (
        ML_AI,
        "scikit-learn, TensorFlow, Keras, PyTorch, XGBoost, LightGBM, CatBoost, Deep Learning, Reinforcement Learning, "
        "LLM applications (Ollama, prompt design, RAG, text to SQL)",
        ML_AI_NEW,
    ),
    (
        "Data & MLOps",
        "Pandas, NumPy, SciPy, Streamlit, Plotly, Matplotlib, Seaborn, MLflow, Docker, GitHub Actions, Tableau, Google Drive API",
        (
            "Pandas, NumPy, SciPy, Streamlit, Gradio, Plotly, Matplotlib, Seaborn, MLflow (tracking, model registry, "
            "serving), Docker, GitHub Actions, Hugging Face Spaces, Tableau, Google Drive API",
        ),
    ),
    ("Web & Databases", WEB_ROW, (WEB_ROW,)),
    (
        "Tools",
        "Git, GitHub, Jupyter Notebook, Streamlit Cloud",
        ("Git, GitHub, Jupyter Notebook, Google Colab, Hugging Face Hub, Streamlit Cloud, uv, Claude Code, Codex",),
    ),
)
# Page 1's wordings, tried in this order until the extra lines fit above PAGE_FLOOR: (SUMMARY_TAIL, ML_AI_NEW) indices.
PAGE_ONE_STEPS = (
    ((0, 0), "none"),
    ((1, 0), "the summary's PyPI and Hugging Face sentence shortened to the optimrl one"),
    ((1, 1), "the summary's PyPI and Hugging Face sentence shortened to the optimrl one; 'multi agent workflows' cut from ML & AI"),
    ((1, 2), "the summary's PyPI and Hugging Face sentence shortened to the optimrl one; 'multi agent workflows' and 'GGUF, MCP servers' cut from ML & AI"),
)
EDUCATION_OLD, EDUCATION_NEW = "Master of Education in Science", "Master of Education"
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


NBSP = "\xa0"  # in a wording, keeps the words either side on one line; it is written as a plain space


def wrap(text: str, width: Width, limits: list[float]) -> list[str] | None:
    """Greedy word wrap into at most len(limits) lines, line i no wider than limits[i]. None when it does not fit.

    Words joined by NBSP stay on one line, and the lines have a plain space there."""
    lines: list[str] = []
    for word in (w.replace(NBSP, " ") for w in re.split(rf"[^\S{NBSP}]+", text.strip())):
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
    """The page's own embedded subset of `font` when it has every glyph in `text`, else the base-14 font with the same metrics.

    A subset used only inside a form XObject (as on a page put in reading order) is linked from the page's own resources
    first, since text inserted on the page can only use those."""
    fonts = page.get_fonts(full=True)
    direct = {ref: xref for xref, *_, ref, _enc, referencer in fonts if referencer == 0}
    for xref, _ext, _kind, basefont, ref, _enc, _referencer in fonts:
        if direct.get(ref, xref) != xref:
            continue  # the page itself uses this name for another font
        if basefont.split("+")[-1] == font and all(fitz.Font(fontbuffer=page.parent.extract_font(xref)[3]).has_glyph(ord(c)) for c in text):
            if ref not in direct:
                page.parent.xref_set_key(page.xref, f"Resources/Font/{ref}", f"{xref} 0 R")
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
    """Move everything below `top` down by `by`."""
    shift_many(page, [(top, by)], fitz)


MOVABLE_ANNOTS = ("Text", "Stamp", "Caret", "FileAttachment")  # set_rect moves these exactly; redaction leaves them alone


def slice_offset(rect: Any, slices: list[tuple[float, float, float]], what: str) -> float:
    """How far `rect` moves: 0 above the first slice, else the offset of the slice that holds it. Stops when it is cut."""
    if rect.y1 <= slices[0][0]:
        return 0.0
    for top, bottom, offset in slices:
        if top <= rect.y0 and rect.y1 <= bottom:
            return offset
    raise SystemExit(f"{what} at {tuple(round(v, 1) for v in rect)} crosses a cut where the page is moved, or would be pushed off it")


def reload_links(page: Any) -> None:
    """Make get_links (here and in a later edit of the same page object) see the links just inserted: insert_link only
    writes the PDF objects, and updating one with page= reloads the page's link table."""
    last = page.annot_xrefs()[-1][0]
    page.parent.update_object(last, page.parent.xref_object(last), page=page)


def shift_many(page: Any, moves: list[tuple[float, float]], fitz: Any) -> None:
    """Move everything below each move's top down by its distance, the moves adding up, keeping the original fonts and
    rules: the page is cut at the moves' tops and each slice placed back lower, from a copy of the page redacted to it
    so no text is drawn twice.

    Links in a moved slice are inserted again, moved with it (redaction deletes them), and annotations of the types in
    MOVABLE_ANNOTS are moved with it too. Any other annotation or form field in a moved slice, or a link or annotation
    across a cut, stops the tool before the page is changed. Those above the first cut are left as they are."""
    moves = sorted(moves)
    width, height = page.rect.width, page.rect.height
    slices, offset = [], 0.0
    for i, (top, by) in enumerate(moves):
        offset += by
        bottom = moves[i + 1][0] if i + 1 < len(moves) else height - offset
        if bottom < top:
            raise SystemExit(f"Moving the page down by {offset} would push its slice from y = {top} off the page")
        slices.append((top, bottom, offset))
    links = [(link, slice_offset(fitz.Rect(link["from"]), slices, "A link")) for link in page.get_links()]
    for widget in page.widgets():
        if slice_offset(widget.rect, slices, "A form field"):
            raise SystemExit(f"A form field at {tuple(round(v, 1) for v in widget.rect)} is in a part of page {page.number + 1} that moves down; move it by hand.")
    annots = []
    for annot in page.annots():
        kind = annot.type[1]
        dy = slice_offset(annot.rect, slices, f"A {kind} annotation")
        if dy and kind not in MOVABLE_ANNOTS:
            raise SystemExit(
                f"A {kind} annotation at {tuple(round(v, 1) for v in annot.rect)} is in a part of page {page.number + 1} that "
                f"moves down, and only {', '.join(MOVABLE_ANNOTS)} annotations can be moved; remove it or move it by hand."
            )
        annots.append((annot.xref, annot.rect, dy))
    for link, dy in links:
        if dy:
            page.delete_link(link)
    copies = fitz.open()
    for top, bottom, _ in slices:
        copies.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
        for rect in (fitz.Rect(0, 0, width, top), fitz.Rect(0, bottom, width, height)):
            if not rect.is_empty:
                copies[-1].add_redact_annot(rect, fill=False)
        copies[-1].apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    page.add_redact_annot(fitz.Rect(0, moves[0][0], width, height), fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    for i, (top, bottom, offset) in enumerate(slices):
        page.show_pdf_page(fitz.Rect(0, top + offset, width, bottom + offset), copies, i, clip=fitz.Rect(0, top, width, bottom))
    copies.close()
    if any(dy for _, dy in links):
        for link, dy in links:
            if dy:
                page.insert_link({key: value for key, value in link.items() if key not in ("xref", "id")} | {"from": link["from"] + (0, dy, 0, dy)})
        reload_links(page)
    for xref, rect, dy in annots:
        if dy:
            page.load_annot(xref).set_rect(rect + (0, dy, 0, dy))
    found = sorted((link["kind"], *(round(v, 2) for v in link["from"])) for link in page.get_links())
    want = sorted((link["kind"], *(round(v, 2) for v in link["from"] + (0, dy, 0, dy))) for link, dy in links)
    found_annots = sorted((a.xref, *(round(v, 2) for v in a.rect)) for a in page.annots())
    want_annots = sorted((xref, *(round(v, 2) for v in rect + (0, dy, 0, dy))) for xref, rect, dy in annots)
    if found != want or found_annots != want_annots:
        raise SystemExit(f"Page {page.number + 1}'s links or annotations did not move with its text: {found} {found_annots}")


@dataclass(frozen=True)
class Entry:
    name: str  # bold, then the separator and the italic label
    label: str
    tech: str  # the grey italic line below
    bullet: tuple[str, ...]  # candidate wordings, preferred first
    lines: int  # the bullet's most lines
    previous_tech: tuple[str, ...] = ()  # tech lines an earlier run of this tool wrote, rewritten to `tech`
    previous: tuple[Entry, ...] = ()  # the entry's wordings from earlier runs, each rewritten in place to this one


QWEN = Entry(QWEN_NAME, QWEN_LABEL, QWEN_TECH, QWEN_BULLET, QWEN_LINES)
# Checked against PyPI: optimrl (GRPO with group relative advantages, clipped updates and a KL penalty; numpy and torch,
# published by a GitHub Actions workflow), StatClean and outlier-cleaner (numpy, pandas, scipy, matplotlib, seaborn),
# marimo-ipynb 0.3.2 (read-only notebook previews for marimo); and NetworkX pull request 9074, merged (the minimum_cut
# documentation). The bullet names only these, so the tech line names only their stack.
LIBRARIES_BULLET = (
    "optimrl: critic free GRPO reinforcement learning with group relative advantages, clipped policy updates and KL "
    "regularisation. StatClean and outlier-cleaner: statistical outlier detection."
)
MARIMO = "marimo-ipynb: read-only Jupyter notebook previews for marimo."
MARIMO_SHORT = "marimo-ipynb: read-only notebook previews for marimo."
NETWORKX = "Merged documentation contribution to NetworkX (minimum_cut sink-reachability partition), PR #9074."
NETWORKX_WRAP = NETWORKX.replace("PR #", f"PR{NBSP}#")  # the same words, the pull request number kept beside "PR"
# The committed CV's entry (with, from an earlier run still, the tech line in previous_tech), rewritten to LIBRARIES.
LIBRARIES_BEFORE = Entry(
    "Open Source ML Libraries",
    "PyPI",
    "Python, PyTorch, NumPy, SciPy, GitHub Actions",
    (LIBRARIES_BULLET,),
    2,
    previous_tech=("Python, PyTorch, scikit-learn, SHAP, GitHub Actions",),
)
LIBRARIES = Entry(
    "Open Source Libraries",
    "PyPI and NetworkX",
    "Python, PyTorch, NumPy, SciPy, NetworkX, marimo, GitHub Actions",
    (  # preferred first; the NetworkX sentence is in every one
        f"{LIBRARIES_BULLET} {MARIMO} {NETWORKX_WRAP}",
        f"{LIBRARIES_BULLET} {MARIMO_SHORT} {NETWORKX_WRAP}",
        f"{LIBRARIES_BULLET} {NETWORKX_WRAP}",
    ),
    4,
    previous=(LIBRARIES_BEFORE,),
)
AGENT_TRIO = Entry(
    "Agent Trio, AI Event Planner",
    "Hackathon",
    "Next.js, TypeScript, Zod, LLM agents, Vercel",
    (
        "Three LLM agents plan an event, build its schedule, budget and checklist, and critique it; code checks override "
        "the models on budget totals, time clashes and deadlines. Zod validated JSON output, tested with mocked model calls.",
    ),
    2,
)
NEW_ENTRIES = (  # entry, the entry it follows, whether it is left out when the page has no room for it
    (QWEN, LAST_ENTRY, False),
    (LIBRARIES, QWEN_NAME, False),
    (AGENT_TRIO, LIBRARIES.name, True),
)


Row = tuple[float, str]  # a text line's baseline and text


def page_rows(page: Any) -> list[Row]:
    """The page's text lines, top to bottom, without blank ones."""
    return [(line[0]["origin"][1], line_text(line)) for line in span_lines(page_spans(page)) if line_text(line)]


def close_below(rows: list[Row], i: int) -> bool:
    """Whether row i + 1 is the line right below row i in one entry: no further down than LINE_GAP."""
    return i + 1 < len(rows) and 0 < rows[i + 1][0] - rows[i][0] <= LINE_GAP


def bullet_end(rows: list[Row], i: int, bullets: tuple[str, ...]) -> int | None:
    """The last row of the one of `bullets` that starts on row i, after any bullet glyph, and ends on the rows close
    below it, or None when none does. The row after its last must not be a line of the same bullet (close below and
    without a bullet glyph), so a bullet is not taken for the first lines of a longer one."""
    for bullet in bullets:
        want, got, j = squeezed(bullet), squeezed(re.sub(r"^\W+", "", rows[i][1])), i
        while len(got) < len(want) and close_below(rows, j):
            j += 1
            got += squeezed(rows[j][1])
        if got == want and not (close_below(rows, j) and not rows[j + 1][1].startswith("•")):
            return j
    return None


def bullet_at(rows: list[Row], i: int, bullets: tuple[str, ...]) -> bool:
    """Whether one of `bullets` starts on row i and ends on the rows close below it (see bullet_end)."""
    return bullet_end(rows, i, bullets) is not None


def entry_parts(rows: list[Row], new: Entry) -> dict[str, list[int]]:
    """Where each part of the entry is: the rows with the heading and its label, the tech line and the bullet's start."""
    return {
        "heading": [i for i, (_, t) in enumerate(rows) if t.startswith(new.name) and t.endswith(new.label)],
        "tech line": [i for i, (_, t) in enumerate(rows) if t in (new.tech, *new.previous_tech)],
        "bullet": [i for i in range(len(rows)) if bullet_at(rows, i, new.bullet)],
    }


def entry_on_page(page: Any, new: Entry) -> bool:
    """Whether the page has the whole entry, each part once and right below the one before. False when it has none of it.

    Stops on part of the entry, on a part found more than once, or on parts that are not one entry's consecutive lines."""
    rows = page_rows(page)
    found = entry_parts(rows, new)
    if not any(found.values()):
        return False
    many = {part: len(at) for part, at in found.items() if len(at) > 1}
    if many:
        raise SystemExit(
            f"The page has the {new.name} entry's {' and '.join(many)} more than once "
            f"({', '.join(f'{n} copies of the {part}' for part, n in many.items())}). Remove the extra copies by hand."
        )
    if not all(found.values()):
        have, lack = ([part for part, at in found.items() if bool(at) is want] for want in (True, False))
        raise SystemExit(
            f"The page has only part of the {new.name} entry (found the {', '.join(have)}; missing the {', '.join(lack)}). "
            "Start again from a CV without it, or finish it by hand."
        )
    heading, tech, bullet = (at[0] for at in found.values())
    if not (tech == heading + 1 and bullet == tech + 1 and close_below(rows, heading) and close_below(rows, tech)):
        raise SystemExit(
            f"The {new.name} entry's heading, tech line and bullet are on the page but are not one entry (at y = "
            f"{', '.join(f'{rows[i][0]:.2f}' for i in (heading, tech, bullet))}, expected consecutive lines at most {LINE_GAP} apart). "
            "Start again from a CV without it, or fix it by hand."
        )
    return True


def update_tech(page: Any, new: Entry, fitz: Any) -> None:
    """Rewrite the entry's tech line to `new.tech` when it reads one of `new.previous_tech`, in its place and style."""
    spans = [s for s in page_spans(page) if s["text"] in (new.tech, *new.previous_tech)]
    if len(spans) != 1:
        raise SystemExit(f"Expected one span reading {new.name}'s tech line, {new.tech!r} or one of {new.previous_tech}, found {len(spans)}")
    span = spans[0]
    if span["text"] == new.tech:
        return
    if span["origin"][0] + text_width(new.tech, style_of(span), fitz) > TEXT_EDGE:
        raise SystemExit(f"{new.tech!r} would end past x = {TEXT_EDGE}")
    x0, y0, x1, y1 = span["bbox"]
    page.add_redact_annot(fitz.Rect(x0, y0 + TECH_INSET, x1, y1), fill=False)  # clear of the heading's descenders above
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    insert_span(page, span["origin"], new.tech, style_of(span), fitz)
    if [s["text"] for s in page_spans(page) if s["text"] in (new.tech, *new.previous_tech)] != [new.tech]:
        raise SystemExit(f"{new.name}'s tech line did not change to {new.tech!r}")


def lowest(page: Any) -> float:
    """The bottom of the lowest text or drawing on the page."""
    spans = [s["bbox"][3] for s in page_spans(page) if s["text"].strip()]
    return max([*spans, *(d["rect"][3] for d in page.get_drawings())])


def entry_state(page: Any, new: Entry) -> Entry | None:
    """Which of `new` and its earlier wordings (`new.previous`) the page has, whole and once; None for none of them.

    Stops on part of a wording (see entry_on_page) or on more than one wording."""
    found = [state for state in (new, *new.previous) if entry_on_page(page, state)]
    if len(found) > 1:
        raise SystemExit(
            f"The page has the {new.name} entry in more than one wording ({', '.join(f'{e.name} | {e.label}' for e in found)}). "
            "Remove the extra copies by hand."
        )
    return found[0] if found else None


def add_entry(page: Any, new: Entry, after: str, fitz: Any, optional: bool = False) -> bool:
    """Add `new` after the entry headed `after`, in PATTERN_ENTRY's look, moving the sections below it down.

    A page with the whole entry, once and in order (an earlier run), is left as it is, apart from a tech line in one of
    `new.previous_tech`, which is rewritten in place; one with the whole entry in one of its earlier wordings
    (`new.previous`) has it rewritten in place (see rewrite_entry); one with only some of it, with a part twice or out of
    place, or with more than one wording, stops with an error (see entry_state). When the sections below would end under
    PAGE_FLOOR, an optional entry is left out and a required one stops the tool. Returns whether the entry is on the page."""
    state = entry_state(page, new)
    if state is new:
        update_tech(page, new, fitz)
        return True
    if state is not None:
        rewrite_entry(page, state, new, fitz)
        return True
    lines = text_lines(page)
    pattern, _ = entry(lines, PATTERN_ENTRY)
    space = entry_spacing(lines)
    last, below = entry(lines, after)
    if below is None:
        raise SystemExit(f"Nothing follows {after!r}")
    look = entry_look(page_spans(page), [t.line.baseline for t in pattern], PATTERN_ENTRY)
    text = entry_bullet(new, look, fitz)
    by = space.height(len(text))
    if lowest(page) + by > PAGE_FLOOR:
        if optional:
            return False
        raise SystemExit(f"Moving the page down by {by} for {new.name!r} would end it below y = {PAGE_FLOOR}")
    shift_down(page, (last[-1].line.bottom + below.line.top) / 2, by, fitz)
    top = last[-1].line.baseline + space.after
    draw_entry(page, new, text, look, (top, top + space.tech, top + space.tech + space.bullet), space.pitch, fitz)
    return True


@dataclass(frozen=True)
class Look:
    """The spans an entry's look is copied from: its heading's name, separator and label, tech line, bullet glyph and
    the first line of its bullet's text."""
    name: dict[str, Any]
    sep: dict[str, Any]
    label: dict[str, Any]
    tech: dict[str, Any]
    dot: dict[str, Any]
    body: dict[str, Any]


def entry_look(spans: Spans, baselines: list[float], name: str) -> Look:
    """The look of the entry headed `name`, whose heading, tech line and first bullet line are on `baselines`."""
    heading = [s for s in at_baseline(spans, baselines[0]) if s["text"].strip()]
    if len(heading) != 3 or heading[0]["text"] != name:
        raise SystemExit(f"Expected {name!r} to have a name, separator and label, found {[s['text'] for s in heading]}")
    tech = [s for s in at_baseline(spans, baselines[1]) if s["text"].strip()]
    bullet = [s for s in at_baseline(spans, baselines[2]) if s["text"].strip()]
    if len(tech) != 1 or len(bullet) != 2 or bullet[0]["text"].strip() != "•":
        raise SystemExit(f"Expected {name!r} to have one tech line span and a bullet glyph and text, found {[s['text'] for s in tech + bullet]}")
    return Look(*heading, tech[0], *bullet)


def entry_spacing(lines: list[TextLine]) -> Spacing:
    return spacing([t.line.baseline for t in entry(lines, PATTERN_ENTRY)[0]], [t.line.baseline for t in entry(lines, LAST_ENTRY)[0]])


def entry_bullet(new: Entry, look: Look, fitz: Any) -> list[str]:
    """The bullet's lines in the first of `new.bullet` that fits in `new.lines` lines from `look`'s bullet text to TEXT_EDGE."""
    style = style_of(look.body)
    return choose(new.bullet, lambda s: text_width(s, style, fitz), [TEXT_EDGE - look.body["origin"][0]] * new.lines)


def draw_entry(page: Any, new: Entry, text: list[str], look: Look, at: tuple[float, float, float], pitch: float, fitz: Any, dot: bool = True) -> None:
    """Write the entry in `look`, its heading, tech line and first bullet line on the baselines `at`, the bullet's lines
    `pitch` apart. The bullet glyph is left out unless `dot`."""
    heading, tech, first = at
    x = look.name["origin"][0]
    insert_span(page, (x, heading), new.name, style_of(look.name), fitz)
    x += text_width(new.name, style_of(look.name), fitz)
    insert_span(page, (x, heading), look.sep["text"], style_of(look.sep), fitz)
    insert_span(page, (x + look.label["origin"][0] - look.sep["origin"][0], heading), new.label, style_of(look.label), fitz)
    insert_span(page, (look.tech["origin"][0], tech), new.tech, style_of(look.tech), fitz)
    if dot:
        insert_span(page, (look.dot["origin"][0], first), look.dot["text"], style_of(look.dot), fitz)
    for i, words in enumerate(text):
        insert_span(page, (look.body["origin"][0], first + i * pitch), words, style_of(look.body), fitz)


def heading_extents(look: Look, name: str, label: str, fitz: Any) -> list[tuple[float, float]]:
    """Where draw_entry puts a heading's name, separator and label in `look`: the left and right edge of each."""
    x = look.name["origin"][0]
    sep = x + text_width(name, style_of(look.name), fitz)
    at = sep + look.label["origin"][0] - look.sep["origin"][0]
    return [(x, sep), (sep, sep + text_width(look.sep["text"], style_of(look.sep), fitz)), (at, at + text_width(label, style_of(look.label), fitz))]


def heading_links(page: Any, old: Entry, look: Look, cleared: list[Any], fitz: Any) -> list[tuple[dict[str, Any], int, int]]:
    """The links over the text rewrite_entry clears (`cleared`: the heading's name, separator and label, then the tech
    line and the bullet's text), each with the first and last heading part (0 name, 1 separator, 2 label) it covers.

    Stops, before the page changes, on a link over the tech line or the bullet, whose words are rewritten and wrapped
    again, or over only part of a heading part: neither has a place in the new entry. A link over whole heading parts
    is moved with them (see rewrite_entry)."""
    found = []
    for link in page.get_links():
        rect = fitz.Rect(link["from"])
        hit = [i for i, area in enumerate(cleared) if min((rect & area).width, (rect & area).height) > 0.5]  # not just touching
        if not hit:
            continue
        where = f"A link at {tuple(round(v, 1) for v in rect)} (to {link.get('uri') or link.get('page')!r})"
        if max(hit) > 2:
            raise SystemExit(
                f"{where} is over {old.name!r}'s tech line or bullet, which are rewritten and wrapped again, so the link has no "
                "place in the new entry. Remove it, rewrite the entry, then add it again by hand."
            )
        first, last = min(hit), max(hit)
        if rect.x0 > cleared[first].x0 + 1 or rect.x1 < cleared[last].x1 - 1:
            raise SystemExit(
                f"{where} covers only part of {old.name!r}'s heading ({' '.join(s['text'] for s in (look.name, look.sep, look.label)[first : last + 1])!r}), "
                "so it has no place in the new heading. Remove it, rewrite the entry, then add it again by hand."
            )
        found.append((link, first, last))
    return found


def rewrite_entry(page: Any, old: Entry, new: Entry, fitz: Any) -> None:
    """Rewrite the entry `old`, whole on the page, as `new`, in its place and look: heading, label, tech line and bullet.
    Only the lines entry_state matched are rewritten: the heading, the tech line and the bullet's own lines (bullet_end),
    so a line below them that is not part of the bullet (a note) stays, moved down with everything else below the
    bullet, a bullet line pitch for each line the bullet gains. The bullet glyph stays.

    A link over whole parts of the heading (its name, separator or label) is kept, its target too, and moved to where
    those parts are in the new heading. Stops before the page changes on any other link over the rewritten text (see
    heading_links), if the bullet would lose lines (that would leave a gap), or if the page would end below
    PAGE_FLOOR; and afterwards if the page does not have `new` whole, `old` gone, and the heading's links in place."""
    rows = page_rows(page)
    heading, tech, start = (at[0] for at in entry_parts(rows, old).values())  # each once: entry_state found `old` whole
    end = bullet_end(rows, start, old.bullet)
    if end is None or end + 1 == len(rows):
        raise SystemExit(f"Nothing follows {old.name!r}'s bullet")
    bullet = [y for y, _ in rows[start : end + 1]]
    lines, spans = text_lines(page), page_spans(page)
    bottom = max(s["bbox"][3] for s in at_baseline(spans, bullet[-1]) if s["text"].strip())
    top = min(s["bbox"][1] for s in at_baseline(spans, rows[end + 1][0]) if s["text"].strip())  # the line below, kept
    look = entry_look(spans, [rows[i][0] for i in (heading, tech, start)], old.name)
    if (look.label["text"], look.tech["text"]) not in ((old.label, tech) for tech in (old.tech, *old.previous_tech)):
        raise SystemExit(f"{old.name!r} reads {look.label['text']!r} and {look.tech['text']!r}, not the entry expected")
    text = entry_bullet(new, look, fitz)
    pitch = entry_spacing(lines).pitch
    by = (len(text) - len(bullet)) * pitch
    if by < 0:
        raise SystemExit(f"{new.name!r} would have a shorter bullet than {old.name!r}, leaving a gap")
    if lowest(page) + by > PAGE_FLOOR:
        raise SystemExit(f"Moving the page down by {by} for {new.name!r} would end it below y = {PAGE_FLOOR}")
    x0, y0, x1, y1 = look.tech["bbox"]
    cleared = [
        *(fitz.Rect(s["bbox"]) for s in (look.name, look.sep, look.label)),
        fitz.Rect(x0, y0 + TECH_INSET, x1, y1),  # clear of the heading's descenders above
        *(fitz.Rect(s["bbox"]) for y in bullet for s in at_baseline(spans, y) if s["origin"][0] >= look.body["origin"][0]),
    ]
    links = heading_links(page, old, look, cleared, fitz)
    for link, _, _ in links:
        page.delete_link(link)
    for rect in cleared:
        page.add_redact_annot(rect, fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    if by:
        shift_down(page, (bottom + top) / 2, by, fitz)
    at = (rows[heading][0], rows[tech][0], rows[start][0])
    draw_entry(page, new, text, look, at, pitch, fitz, dot=False)
    was, now = heading_extents(look, old.name, old.label, fitz), heading_extents(look, new.name, new.label, fitz)
    moved = [
        {key: value for key, value in link.items() if key not in ("xref", "id")}
        | {"from": link["from"] + (now[first][0] - was[first][0], 0, now[last][1] - was[last][1], 0)}
        for link, first, last in links
    ]
    for link in moved:
        page.insert_link(link)
    if moved:
        reload_links(page)
    if entry_state(page, new) is not new:
        raise SystemExit(f"{old.name!r} did not change to {new.name!r}")
    kept = {(link["kind"], link.get("uri"), *(round(v, 2) for v in link["from"])) for link in page.get_links()}
    if not all((link["kind"], link.get("uri"), *(round(v, 2) for v in link["from"])) in kept for link in moved):
        raise SystemExit(f"The links on {old.name!r}'s heading did not move to {new.name!r}'s")


def replace_span(page: Any, old: str, new: str, fitz: Any) -> None:
    """Swap the one span reading `old` for `new`, in its place and style. A span already reading `new` is left as it is.

    The spans to its right on the line (a date) are drawn again after it, so the line still reads left to right."""
    spans = page_spans(page)
    found = [s for s in spans if s["text"] in (old, new)]
    if len(found) != 1:
        raise SystemExit(f"Expected one span reading {old!r} or {new!r}, found {len(found)}")
    span = found[0]
    if span["text"] == new:
        return
    right = [s for s in at_baseline(spans, span["origin"][1]) if s["origin"][0] > span["origin"][0] and s["text"].strip()]
    for each in (span, *right):
        page.add_redact_annot(fitz.Rect(each["bbox"]), fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    insert_span(page, span["origin"], new, style_of(span), fitz)
    for each in right:
        insert_span(page, each["origin"], each["text"], style_of(each), fitz)


Spans = list[dict[str, Any]]


def section(lines: list[Spans], heading: str, end: str) -> list[Spans]:
    """The lines between the one reading `heading` and the one reading `end`."""
    found = [[i for i, line in enumerate(lines) if line_text(line) == text] for text in (heading, end)]
    if any(len(at) != 1 for at in found):
        raise SystemExit(f"Expected one line reading each of {heading!r} and {end!r}")
    return lines[found[0][0] + 1 : found[1][0]]


@dataclass(frozen=True)
class Block:
    """Lines of text to rewrite: a summary's tail, or a skills row's values (each line without the row's label)."""
    lines: list[Spans]
    below: float  # the top of the next line on the page

    def text(self) -> str:
        return " ".join(line_text(line) for line in self.lines)


def page_one_blocks(page: Any) -> tuple[Block, dict[str, Block]]:
    """The summary from line 5, and each skills row's values by label, read from the page."""
    lines = span_lines(page_spans(page))
    summary = section(lines, SUMMARY_HEADING, SKILLS_HEADING)
    if len(summary) < 5 or not line_text(summary[3]).endswith(SUMMARY_LEAD):
        raise SystemExit(f"Expected the summary's line 4 to end with {SUMMARY_LEAD!r}")
    skills_heading = next(line for line in lines if line_text(line) == SKILLS_HEADING)
    tail = Block(summary[4:], min(s["bbox"][1] for s in skills_heading))
    rows: list[tuple[str, list[Spans]]] = []
    for line in section(lines, SKILLS_HEADING, EXPERIENCE_HEADING):
        if "Bold" in line[0]["font"]:
            rows.append((line[0]["text"].strip(), [line[1:]]))
        elif rows:
            rows[-1][1].append(line)
        else:
            raise SystemExit(f"Skills line without a label: {line_text(line)!r}")
    if [label for label, _ in rows] != [label for label, *_ in SKILL_ROWS]:
        raise SystemExit(f"Expected the skills rows {[label for label, *_ in SKILL_ROWS]}, found {[label for label, _ in rows]}")
    experience = next(line for line in lines if line_text(line) == EXPERIENCE_HEADING)
    tops = [min(s["bbox"][1] for s in found[0]) for _, found in rows[1:]] + [min(s["bbox"][1] for s in experience)]
    return tail, {label: Block(found, top) for (label, found), top in zip(rows, tops, strict=True)}


@dataclass(frozen=True)
class PageOnePlan:
    summary: list[str]  # the summary's lines from line 5
    rows: dict[str, list[str]]  # each skills row's value lines, by label
    extra: int  # lines added to the page
    fallback: str  # which shorter wordings were used, from PAGE_ONE_STEPS


def plan_page_one(width: Width, summary_width: float, value_width: float, old: dict[str, int], spare: int) -> PageOnePlan:
    """The first of PAGE_ONE_STEPS whose lines, beyond the `old` line counts ("summary" and each row label), fit in `spare` lines."""
    for (summary_at, ml_at), fallback in PAGE_ONE_STEPS:
        summary = choose(SUMMARY_TAIL[summary_at : summary_at + 1], width, [summary_width] * 6)
        rows = {label: choose((new[ml_at if label == ML_AI else 0],), width, [value_width] * 6) for label, _, new in SKILL_ROWS}
        extra = len(summary) - old["summary"] + sum(len(rows[label]) - old[label] for label in rows)
        if extra <= spare:
            return PageOnePlan(summary, rows, extra, fallback)
    raise SystemExit(f"Page 1's new wording needs more than {spare} extra lines even with every fallback")


def page_one_wording(tail: Block, rows: dict[str, Block]) -> str | None:
    """Which of PAGE_ONE_STEPS the page reads, None for the wording before these edits. Stops on anything else."""
    before = tail.text() in (" ".join(SUMMARY_OLD), " ".join(SUMMARY_NEW)) and all(rows[label].text() == old for label, old, _ in SKILL_ROWS)
    if before:
        return None
    for (summary_at, ml_at), fallback in PAGE_ONE_STEPS:
        if tail.text() == SUMMARY_TAIL[summary_at] and all(rows[label].text() == new[ml_at if label == ML_AI else 0] for label, _, new in SKILL_ROWS):
            return fallback
    raise SystemExit(f"Page 1's summary and skills are neither the old wording nor the new: {tail.text()!r}")


def rewrite_blocks(page: Any, changes: list[tuple[Block, list[str]]], fitz: Any) -> None:
    """Write each block's new lines where it is, a LINE_PITCH apart, moving everything below a block down for each line
    it gains. All the moves are made at once, so the moved text is copied only once."""
    changes = [(block, lines) for block, lines in changes if [line_text(line) for line in block.lines] != lines]
    if any(len(lines) < len(block.lines) for block, lines in changes):
        raise SystemExit("A rewritten block would leave a gap")
    if not changes:
        return
    for block, _ in changes:
        for line in block.lines:
            for span in line:
                page.add_redact_annot(fitz.Rect(span["bbox"]), fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    moves = [
        ((max(s["bbox"][3] for s in block.lines[-1]) + block.below) / 2, (len(lines) - len(block.lines)) * LINE_PITCH)
        for block, lines in changes
        if len(lines) > len(block.lines)
    ]
    if moves:
        shift_many(page, moves, fitz)
    for block, lines in changes:
        first = next(s for s in block.lines[0] if s["text"].strip())
        x, baseline = first["origin"]
        baseline += sum(by for top, by in moves if top < baseline)
        for i, words in enumerate(lines):
            insert_span(page, (x, baseline + i * LINE_PITCH), words, style_of(first), fitz)


def edit_page_one(page: Any, fitz: Any) -> str:
    """Rewrite the summary's tail and the skills rows, with the wording that fits above PAGE_FLOOR. Returns the fallback used."""
    tail, rows = page_one_blocks(page)
    found = page_one_wording(tail, rows)
    if found is not None:
        return found
    style = style_of(next(s for s in tail.lines[0] if s["text"].strip()))
    width = lambda s: text_width(s, style, fitz)  # noqa: E731
    x = {name: next(s for s in block.lines[0] if s["text"].strip())["origin"][0] for name, block in (("summary", tail), *rows.items())}
    spare = int((PAGE_FLOOR - lowest(page)) // LINE_PITCH)
    old = {"summary": len(tail.lines), **{label: len(block.lines) for label, block in rows.items()}}
    plan = plan_page_one(width, TEXT_EDGE - x["summary"], TEXT_EDGE - x[ML_AI], old, spare)
    rewrite_blocks(page, [(tail, plan.summary), *((rows[label], plan.rows[label]) for label, *_ in SKILL_ROWS)], fitz)
    return plan.fallback


def line_numbers(words: list[tuple[Any, ...]]) -> list[int]:
    """Each word's line on the page, counted from the top: words whose bottoms are within 3 pt of each other share one."""
    bottoms = sorted({round(w[3], 2) for w in words})
    number: dict[float, int] = {}
    for i, bottom in enumerate(bottoms):
        number[bottom] = 0 if i == 0 else number[bottoms[i - 1]] + (bottom - bottoms[i - 1] > 3)
    return [number[round(w[3], 2)] for w in words]


def in_reading_order(page: Any) -> bool:
    """Whether the page's text, in the order it is drawn, reads from the top line to the bottom one, and left to right
    on each line (a bullet glyph drawn after its text is out of order)."""
    words = page.get_text("words", sort=False)
    keys = list(zip(line_numbers(words), (w[0] for w in words), strict=True))
    return keys == sorted(keys)


def bands(page: Any) -> list[tuple[float, float]]:
    """The page cut into horizontal bands, top to bottom, each holding one line of text or a rule (or several that overlap)."""
    items = sorted(
        [(min(s["bbox"][1] for s in line), max(s["bbox"][3] for s in line)) for line in span_lines(page_spans(page))]
        + [(d["rect"][1], d["rect"][3]) for d in page.get_drawings()]
    )
    groups: list[list[float]] = []
    for top, bottom in items:
        if groups and top < groups[-1][1] - 1:  # overlaps the band above by more than 1 pt
            groups[-1][1] = max(groups[-1][1], bottom)
        else:
            groups.append([top, bottom])
    cuts = [(a[1] + b[0]) / 2 for a, b in zip(groups, groups[1:], strict=False)]
    edges = [0.0, *cuts, page.rect.height]
    return list(zip(edges, edges[1:], strict=False))


Region = tuple[float, float, float, float]  # x0, y0, x1, y1


def regions(cut: list[tuple[float, float]], words: list[tuple[Any, ...]], width: float) -> list[Region]:
    """The bands in `cut` regrouped so that drawing them in turn reads top to bottom, and left to right on each line.

    `words` are the page's words in the order drawn. Neighbouring bands whose words are drawn in reading order are
    joined, since fewer bands make a smaller file. A one line band drawn out of order (a bullet glyph drawn after its
    text, say) is cut into pieces side by side, each drawn in order."""
    lines = line_numbers(words)
    keyed = [(line, w[0], i, w) for i, (line, w) in enumerate(zip(lines, words, strict=True))]

    def within(top: float, bottom: float) -> list[tuple[int, float, int, tuple[Any, ...]]]:
        return [k for k in keyed if top <= (k[3][1] + k[3][3]) / 2 < bottom]

    def in_order(top: float, bottom: float) -> bool:
        found = [k[:2] for k in within(top, bottom)]  # in the order drawn
        return found == sorted(found)

    def pieces(top: float, bottom: float) -> list[Region]:
        found = within(top, bottom)
        if len({k[0] for k in found}) != 1:
            return [(0.0, top, width, bottom)]
        groups: list[list[tuple[int, float, int, tuple[Any, ...]]]] = []
        for k in sorted(found, key=lambda k: k[1]):
            if groups and k[2] > groups[-1][-1][2]:
                groups[-1].append(k)
            else:
                groups.append([k])
        edges = [(max(k[3][2] for k in a), min(k[3][0] for k in b)) for a, b in zip(groups, groups[1:], strict=False)]
        if any(left > right for left, right in edges):
            return [(0.0, top, width, bottom)]
        xs = [0.0, *((left + right) / 2 for left, right in edges), width]
        return [(x0, top, x1, bottom) for x0, x1 in zip(xs, xs[1:], strict=False)]

    found: list[Region] = []
    run: tuple[float, float] | None = None
    for top, bottom in cut:
        if run and in_order(run[0], bottom):
            run = (run[0], bottom)
            continue
        if run:
            found.append((0.0, run[0], width, run[1]))
        run = (top, bottom) if in_order(top, bottom) else None
        if run is None:
            found.extend(pieces(top, bottom))
    if run:
        found.append((0.0, run[0], width, run[1]))
    return found


def put_in_reading_order(page: Any, fitz: Any) -> None:
    """Redraw the page as a top to bottom sequence of regions (see `regions`), each a copy of the page redacted to it.

    A page that already reads top to bottom is left as it is. The page object keeps its links and its place in the
    document's structure; only its content and resources are replaced. Stops unless the result reads top to bottom
    with exactly the words it had."""
    if in_reading_order(page):
        return
    doc, number = page.parent, page.number
    words = sorted(w[4] for w in page.get_text("words"))
    width, height = page.rect.width, page.rect.height
    copies = fitz.open()
    parts = regions(bands(page), page.get_text("words", sort=False), width)
    for x0, y0, x1, y1 in parts:
        copies.insert_pdf(doc, from_page=number, to_page=number)  # a deep copy each time, so one band's redaction leaves the others alone
        copy = copies[-1]
        for rect in (fitz.Rect(0, 0, width, y0), fitz.Rect(0, y1, width, height), fitz.Rect(0, y0, x0, y1), fitz.Rect(x1, y0, width, y1)):
            if not rect.is_empty:
                copy.add_redact_annot(rect, fill=False)
        copy.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    contents = page.get_contents()
    doc.update_stream(contents[0], b"")
    doc.xref_set_key(page.xref, "Contents", f"{contents[0]} 0 R")
    doc.xref_set_key(page.xref, "Resources", "<<>>")
    for i, (x0, y0, x1, y1) in enumerate(parts):
        rect = fitz.Rect(x0, y0, x1, y1) + (-2, -2, 2, 2) & page.rect  # a little slack for ink outside the glyph boxes
        page.show_pdf_page(rect, copies, i, clip=rect)
    copies.close()
    if not in_reading_order(page) or sorted(w[4] for w in page.get_text("words")) != words:
        raise SystemExit(f"Page {number + 1} could not be redrawn in reading order with the same words")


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
    fallback = edit_page_one(doc[0], fitz)
    print(f"page 1 fallback wording: {fallback}")
    delete_last_line(page, KAGGLE_CERT, CERT_ANCHOR, fitz)
    replace_span(page, EDUCATION_OLD, EDUCATION_NEW, fitz)
    for new, after, optional in NEW_ENTRIES:
        if not add_entry(page, new, after, fitz, optional):
            print(f"left out {new.name!r}: page 2 has no room for it above y = {PAGE_FLOOR}")
    for each in doc:
        put_in_reading_order(each, fitz)
    for each in doc:
        print(f"page {each.number + 1}: last text line ends at y = {max(s['bbox'][3] for s in page_spans(each) if s['text'].strip()):.2f}")
    render(doc, args.png_dir, f"{args.target.stem}-after")
    args.target.parent.mkdir(parents=True, exist_ok=True)
    scratch = args.target.with_suffix(".tmp.pdf")
    doc.save(scratch, garbage=4, deflate=True, use_objstms=1)  # 4 merges the fonts each copied region brings back in
    doc.close()
    os.replace(scratch, args.target)
    print(f"wrote {args.target}")


if __name__ == "__main__":
    main()
