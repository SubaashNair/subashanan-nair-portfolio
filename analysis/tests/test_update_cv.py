import re
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import fitz
import pytest

from tools.update_cv import (
    AGENT_TRIO, CERT_ANCHOR, EDUCATION_NEW, EDUCATION_OLD, FORECAST_TECH_NEW, FORECAST_TECH_OLD, KAGGLE_CERT, LAST_ENTRY, LIBRARIES, LIBRARIES_BEFORE,
    LIBRARIES_BULLET, LINE_GAP, LINE_PITCH, LLM_BULLET, LLM_HEAD, LLM_TECH_NEW, ML_AI, ML_AI_NEW, NBSP, NETWORKX, NEW_ENTRIES, PAGE_FLOOR, PAGE_ONE_STEPS, PULSE_BULLET,
    PULSE_BULLET_CURRENT, PULSE_TECH_NEW, QWEN, QWEN_BULLET, QWEN_LABEL, QWEN_LINES, QWEN_NAME, QWEN_TECH, REPO_DIR, RIGHT_EDGE, SKILL_ROWS, SUMMARY_NEW,
    SUMMARY_OLD, SUMMARY_TAIL, TEXT_EDGE, Entry, Spacing, add_entry, bullet_at, bullet_lines, change, choose, delete_last_line, entry, forecast_text,
    in_reading_order, insert_span, line_numbers, line_text, llm_text, lowest, main, page_spans, plan_page_one, pulse_text, put_in_reading_order, regions, replace_bullet,
    replace_span, shift_down, span_lines, spacing, style_of, summary_text, text_lines, wrap,
)

RESULTS = {
    "horizons": [15, 30, 60, 90, 120],
    "keyNumbers": [
        {
            "value": "23%",
            "label": "lower error than persistence for gradient boosting at 15 minutes.",
            "caveat": "95% interval 16 to 30%, from a block bootstrap over the test window.",
        },
        {
            "value": "26%",
            "label": "lower error for Chronos, with no tuning, than gradient boosting at 2 hours.",
            "caveat": "95% interval 17 to 34%, from a block bootstrap over the test window.",
        },
        {"value": "36"},
    ],
    "models": [
        {"id": "persistence", "mae": [2.0]},
        {"id": "seasonal", "mae": [4.0]},
        {"id": "gb", "mae": [1.5]},
        {"id": "mlp", "mae": [1.9]},
        {"id": "chronos", "mae": [2.1]},
    ],
}


def chars(text: str) -> float:
    return float(len(text))


def test_change_names_the_direction() -> None:
    assert change("gradient boosting", 24.6) == "fell 25% with gradient boosting"
    assert change("zero-shot Chronos", -5.2) == "rose 5% with zero-shot Chronos"


def test_forecast_text_uses_only_numbers_from_the_results() -> None:
    preferred, full, short = forecast_text(RESULTS)
    assert preferred == (
        "Leakage safe 15 minute traffic forecasting benchmark across a 36 sensor network. "
        "Gradient boosting cut MAE 23% (95% interval 16 to 30%) versus persistence at 15 minutes; "
        "zero-shot Chronos beat it by 26% at 2 hours."
    )
    assert full == (
        "Leakage safe 15 minute traffic forecasting benchmark across a 36 sensor network. At 15 minutes versus persistence, "
        "MAE fell 25% with gradient boosting, fell 5% with a spatial MLP and rose 5% with zero-shot Chronos."
    )
    assert short.endswith("At 15 minutes, MAE fell 25% with gradient boosting versus persistence.")


def test_the_two_hour_rival_is_named_when_it_differs() -> None:
    mlp = {**RESULTS, "keyNumbers": [RESULTS["keyNumbers"][0], {**RESULTS["keyNumbers"][1], "label": "lower error for Chronos, with no tuning, than the spatial MLP at 2 hours."}, RESULTS["keyNumbers"][2]]}
    assert forecast_text(mlp)[0].endswith("zero-shot Chronos beat the spatial MLP by 26% at 2 hours.")


def test_the_interval_wording_is_skipped_unless_both_changes_are_reductions() -> None:
    worse = {**RESULTS, "keyNumbers": [RESULTS["keyNumbers"][0], {**RESULTS["keyNumbers"][1], "label": "higher error for Chronos, with no tuning, than gradient boosting at 2 hours."}, RESULTS["keyNumbers"][2]]}
    assert len(forecast_text(worse)) == 2


def test_wrap_respects_each_line_width_and_the_line_count() -> None:
    assert wrap("aa bb cc dd", chars, [5, 5]) == ["aa bb", "cc dd"]
    assert wrap("aa bb cc dd", chars, [5]) is None


def test_wrap_keeps_words_joined_by_a_no_break_space_together_and_writes_a_plain_space() -> None:
    assert wrap(f"aa bb cc{NBSP}dd", chars, [8, 8]) == ["aa bb", "cc dd"]
    assert wrap(f"aa bb{NBSP}cc", chars, [5, 5]) == ["aa", "bb cc"]
    assert wrap(f"aa{NBSP}bb{NBSP}cc", chars, [5, 5]) is None  # too wide for any line, so it does not fit


def test_a_bullet_is_not_taken_for_the_first_lines_of_a_longer_one() -> None:
    rows = [(100.0, "Heading | Label"), (112.0, "Tech"), (125.5, "•  aa bb"), (138.25, "cc dd"), (151.0, "ee"), (168.25, "NEXT")]
    assert bullet_at(rows, 2, ("aa bb cc dd ee",))
    assert not bullet_at(rows, 2, ("aa bb cc dd",))  # ends where a line of the same bullet follows
    assert bullet_at([*rows[:4], (151.0, "•  ee")], 2, ("aa bb cc dd",))  # a new bullet follows


def test_choose_falls_back_to_a_shorter_wording_then_fails() -> None:
    assert choose(("aa bb cc dd ee", "aa bb"), chars, [5, 5]) == ["aa bb"]
    with pytest.raises(SystemExit, match="shorten"):
        choose(("aaaaaa",), chars, [5])


def test_forecast_tech_line_swaps_pydantic_for_what_the_pipeline_uses() -> None:
    assert "Pydantic" in FORECAST_TECH_OLD
    assert FORECAST_TECH_NEW == FORECAST_TECH_OLD.replace("Pydantic", "PyTorch, Chronos")


PULSE = {
    "keyNumbers": [
        {"value": "21%", "label": "of Seberang Perai Selatan residents live more than 3 km by road from a public clinic."},
        {"value": "2,437", "label": "public clinics, schools and Rapid Penang stops mapped."},
        {"value": "58%", "label": "of Penang residents live within 1 km by road of a Rapid Penang stop."},
    ]
}


def test_pulse_text_uses_only_numbers_from_the_results() -> None:
    preferred, spec, short = pulse_text(PULSE)
    assert preferred == (
        "Road distance from every populated 100 m cell in Penang to the nearest of 2,437 public clinics, schools and bus stops. "
        "21% of Seberang Perai Selatan residents live over 3 km from a clinic; 58% of all residents live within 1 km of a bus stop."
    )
    assert spec == (
        "Road distance from every populated 100 m cell in Penang to the nearest public clinic, school and bus stop; "
        "21% of Seberang Perai Selatan residents live over 3 km from a clinic."
    )
    assert short.startswith("Road distance from every populated cell")
    assert all(text.startswith(PULSE_BULLET[-1]) for text in (preferred, spec, short))  # so a later run finds the bullet again


def test_pulse_text_capitalises_a_share_under_1_percent_that_starts_a_sentence() -> None:
    low = {"keyNumbers": [{**PULSE["keyNumbers"][0], "value": "under 1%"}, *PULSE["keyNumbers"][1:]]}
    assert " stops. Under 1% of Seberang Perai Selatan" in pulse_text(low)[0]
    assert "; under 1% of Seberang Perai Selatan" in pulse_text(low)[1]


def test_pulse_tech_line_names_what_the_pipeline_uses() -> None:
    assert "Pydantic" not in PULSE_TECH_NEW and "Penang GeoHub" not in PULSE_TECH_NEW
    assert all(name in PULSE_TECH_NEW for name in ("NetworkX", "rasterio", "Shapely", "pyosmium", "OpenStreetMap", "WorldPop", "DOSM data"))


def raw_line(x: float, baseline: float, text: str, font: str = "Helvetica", size: float = 9.5) -> dict:
    chars = [{"c": c, "bbox": (x + 5 * i, baseline - 9, x + 5 * i + 5, baseline + 3)} for i, c in enumerate(text)]
    return {"bbox": (x, baseline - 10, x + 5 * len(text), baseline + 3), "spans": [{"size": size, "font": font, "origin": (x, baseline), "chars": chars}]}


class FakePage:
    def __init__(self, *lines: dict) -> None:
        self.lines = lines

    def get_text(self, kind: str) -> dict:
        return {"blocks": [{"lines": [line]} for line in reversed(self.lines)]}  # out of order, as inserted text is


def test_bullet_lines_finds_text_an_earlier_run_inserted_beside_its_bullet() -> None:
    page = FakePage(
        raw_line(54.8, 169.7, "•  ", font="LiberationSans"),
        raw_line(63.4, 169.7, "In progress: a reproducible study of how far"),
        raw_line(64.9, 181.1, "and transit stop, using PeGIS"),
        raw_line(64.9, 192.5, "limitations are published ahead of any results."),
        raw_line(50.5, 207.3, "Forecasting Lab", font="LiberationSans-Bold", size=10.0),
    )
    assert [(line.x, line.baseline) for line in bullet_lines(page, PULSE_BULLET)] == [(63.4, 169.7), (64.9, 181.1), (64.9, 192.5)]


def test_bullet_lines_finds_the_original_bullet_and_stops_at_the_next_one() -> None:
    page = FakePage(
        raw_line(54.8, 169.7, "•  Reproducible study of how evenly clinics", font="LiberationSans"),
        raw_line(64.9, 181.1, "schools and transit stops", font="LiberationSans"),
        raw_line(54.8, 192.5, "•  Another bullet", font="LiberationSans"),
    )
    assert [(line.x, line.baseline) for line in bullet_lines(page, PULSE_BULLET)] == [(54.8 + 15, 169.7), (64.9, 181.1)]
    with pytest.raises(SystemExit, match="No line starts with"):
        bullet_lines(page, ("Leakage safe",))

LLM = {
    "keyNumbers": [{}, {}, {"value": "30", "label": "statistics, asked 4 ways each: 120 questions verified against the official release."}],
    "tasks": [
        {"id": "all-tools", "rows": []},
        {"id": "stale-tools", "rows": [
            {"model": "gpt-oss 120B", "role": "cloud", "score": 41},
            {"model": "DeepSeek V4.1 Flash", "role": "cloud", "score": 56},
            {"model": "Open data only", "role": "baseline", "score": 0},
        ]},
    ],
}


def test_llm_text_uses_only_numbers_from_the_results() -> None:
    preferred, short, shortest = llm_text(LLM)
    assert preferred == (
        "Tested whether cloud LLMs find Malaysia's latest official figure when open data lags: 30 DOSM, BNM and MYNIC statistics, 120 verified questions; "
        "with tools, DeepSeek V4.1 Flash gave the latest figure on 56% of out-of-date questions, versus 0% for the open data alone."
    )
    assert short == f"{LLM_HEAD} with tools, DeepSeek V4.1 Flash gave the latest figure on 56% of out-of-date questions, versus 0% for the open data alone."
    assert shortest.endswith("DeepSeek V4.1 Flash was right on 56% of out-of-date questions.")
    assert all(text.startswith(LLM_BULLET[-1]) for text in (preferred, short, shortest))  # so a later run finds the bullet again


def test_llm_text_stops_on_an_unexpected_label() -> None:
    odd = {**LLM, "keyNumbers": [{}, {}, {"value": "30", "label": "questions."}]}
    with pytest.raises(SystemExit, match="Unexpected LLM Eval Lab key number label"):
        llm_text(odd)


def test_llm_tech_line_names_what_the_pipeline_uses() -> None:
    assert "open weight" not in LLM_TECH_NEW and all(name in LLM_TECH_NEW for name in ("Ollama Cloud", "PyMuPDF", "data.gov.my", "MYNIC"))


def test_summary_text_drops_the_kaggle_claim_and_keeps_one_sentence_per_line() -> None:
    assert summary_text(SUMMARY_OLD) == SUMMARY_NEW == (
        "Python, scikit-learn, TensorFlow, Streamlit, Docker and GitHub Actions.",
        "DataCamp certified AI Engineer for Data Scientists.",
    )
    with pytest.raises(SystemExit, match="Kaggle"):
        summary_text(SUMMARY_NEW)


def test_qwen_wording_follows_the_cv_house_style() -> None:
    assert (QWEN_NAME, QWEN_LABEL, QWEN_TECH) == ("Qwen3-4B-Tutor", "Fine Tuned Model (Hugging Face)", "Python, Unsloth, TRL, PEFT, LoRA, GGUF, Colab")
    assert QWEN_BULLET[0] == (
        "LoRA fine tune of Qwen3-4B-Instruct on 2,500 STEM and maths explanations, published as an adapter and Q4_K_M and Q8_0 GGUF builds. "
        "Held out perplexity fell from 5.71 to 2.49; style fit only, no accuracy benchmark run."
    )
    for text in (QWEN_LABEL, *QWEN_BULLET):
        assert "\u2014" not in text and not re.search(r"\b(fine|held|style)-", text, re.IGNORECASE)  # no em dash, no hyphenated compounds
        assert "Kaggle" not in text
    assert all("5.71 to 2.49" in text and "style fit only" in text for text in QWEN_BULLET)  # the fallback keeps the caveat


def test_the_qwen_bullet_fits_the_projects_column_and_falls_back_when_narrower() -> None:
    width = lambda s: fitz.get_text_length(s, fontname="helv", fontsize=9.6)  # noqa: E731
    lines = choose(QWEN_BULLET, width, [RIGHT_EDGE - 54.75] * QWEN_LINES)
    assert " ".join(lines) == QWEN_BULLET[0] and len(lines) == 2
    assert all(54.75 + width(line) <= 553.5 for line in lines)  # inside the section rules as well
    assert " ".join(choose(QWEN_BULLET, chars, [60] * QWEN_LINES)) == QWEN_BULLET[1]
    with pytest.raises(SystemExit, match="shorten"):
        choose(QWEN_BULLET, chars, [40] * QWEN_LINES)


def test_spacing_is_measured_from_two_consecutive_entries() -> None:
    space = spacing([410.25, 422.25, 435.75, 448.5], [465.75, 477.75, 491.25, 504.0])
    assert space == Spacing(tech=12.0, bullet=13.5, pitch=12.75, after=17.25)
    assert (space.height(2), space.height(3)) == (55.5, 68.25)
    with pytest.raises(SystemExit, match="spaced differently"):
        spacing([410.25, 422.25, 435.75, 448.5], [465.75, 477.75, 491.25, 506.0])


def test_entry_finds_one_line_per_baseline_up_to_the_next_heading() -> None:
    page = FakePage(
        raw_line(42.75, 410.25, "Exam Guard, Exam Monitoring App", font="Helvetica-Bold", size=9.6),
        raw_line(203.5, 410.25, "Internal Tool", font="Helvetica-Oblique", size=9.6),
        raw_line(42.75, 422.25, "Rust, Tauri", font="Helvetica-Oblique", size=8.5),
        raw_line(44.75, 435.75, "•", size=9.6),
        raw_line(54.75, 435.75, "LAN proctoring tool", size=9.6),
        raw_line(54.75, 448.5, "UDP discovery", size=9.6),
        raw_line(42.75, 465.75, "Documentation MCP Server", font="Helvetica-Bold", size=9.6),
    )
    found, after = entry(text_lines(page), "Exam Guard")
    assert [t.line.baseline for t in found] == [410.25, 422.25, 435.75, 448.5]
    assert after is not None and after.text == "Documentation MCP Server"
    with pytest.raises(SystemExit, match="No entry headed"):
        entry(text_lines(page), "Qwen3-4B-Tutor")


def test_a_bullet_in_the_redesigned_wording_is_left_alone() -> None:
    page = FakePage(raw_line(54.75, 732.0, "Reproducible study of how far Penang residents live by road from public clinics", size=9.6))
    replace_bullet(page, PULSE_BULLET, ("unused",), fitz=None, current=PULSE_BULLET_CURRENT)  # would need fitz to change anything
    with pytest.raises(SystemExit, match="No line starts with"):
        replace_bullet(page, PULSE_BULLET, ("unused",), fitz=None)


def write_line(page: fitz.Page, baseline: float, parts: list[tuple[str, str]], x: float = 42.75) -> None:
    """Write `parts` (text, base-14 font) side by side on one baseline; a font change keeps each part its own span."""
    for text, font in parts:
        page.insert_text((x, baseline), text, fontname=font, fontsize=9.6)
        x += fitz.get_text_length(text, fontname=font, fontsize=9.6)


def reopened(doc: fitz.Document, path: Path) -> fitz.Document:
    doc.save(path)
    doc.close()
    return fitz.open(path)


@pytest.mark.parametrize("gap", ["\xa0", ""], ids=["no-break space", "positioned gap"])
def test_the_kaggle_certification_goes_even_when_its_words_are_separate_spans(tmp_path: Path, gap: str) -> None:
    doc = fitz.open()
    page = doc.new_page()
    write_line(page, 641.25, [("Google for Education", "hebo"), ("  |  ", "helv"), (CERT_ANCHOR, "heit")])
    write_line(page, 655.5, [("Kaggle", "hebo")])
    # Either a no-break space starts the next span, or there is no space character at all and the gap is only where it starts.
    x = 42.75 + fitz.get_text_length("Kaggle" if gap else "Kaggle ", fontname="hebo", fontsize=9.6)
    write_line(page, 655.5, [(f"{gap}Competition", "helv"), ("  |  Top 100 placement in a global machine learning competition", "heit")], x=x)
    doc = reopened(doc, tmp_path / "cv.pdf")
    page = doc[0]
    spans = [s["text"] for s in page_spans(page)]
    assert "Kaggle" in spans and not any(text.startswith(KAGGLE_CERT) for text in spans)  # what a span by span match missed

    delete_last_line(page, KAGGLE_CERT, CERT_ANCHOR, fitz)
    delete_last_line(page, KAGGLE_CERT, CERT_ANCHOR, fitz)  # a second run finds it gone and changes nothing
    doc = reopened(doc, tmp_path / "deleted.pdf")
    text = doc[0].get_text()
    assert not any(word in text for word in ("Kaggle", "Competition", "Top 100", "placement", "competition"))
    assert CERT_ANCHOR in text and "Google for Education" in text
    doc.close()


@pytest.mark.parametrize("missing", ["heading", "tech line", "bullet"])
def test_a_partial_qwen_entry_stops_the_tool(tmp_path: Path, missing: str) -> None:
    parts = {
        "heading": [(QWEN_NAME, "hebo"), ("  |  ", "helv"), (QWEN_LABEL, "heit")],
        "tech line": [(QWEN_TECH, "heit")],
        "bullet": [("•  ", "helv"), (QWEN_BULLET[1].split(" Held")[0], "helv")],
    }
    doc = fitz.open()
    page = doc.new_page()
    for baseline, part in zip((500.0, 512.0, 525.5), parts, strict=True):
        if part != missing:
            write_line(page, baseline, parts[part])
    if missing != "bullet":
        write_line(page, 538.25, [(f"Held{QWEN_BULLET[1].split(' Held', 1)[1]}", "helv")], x=54.75)  # the bullet's second line
    doc = reopened(doc, tmp_path / "cv.pdf")
    with pytest.raises(SystemExit, match=f"only part of the {QWEN_NAME} entry .*missing the {missing}\\)"):
        add_entry(doc[0], QWEN, LAST_ENTRY, fitz)
    doc.close()


def write_entry(page: fitz.Page, heading: float, tech: float, bullet: float) -> None:
    """The Qwen entry's heading, tech line and two line bullet, at the baselines given (the bullet's second line 12.75 below)."""
    write_line(page, heading, [(QWEN_NAME, "hebo"), ("  |  ", "helv"), (QWEN_LABEL, "heit")])
    write_line(page, tech, [(QWEN_TECH, "heit")])
    first, rest = QWEN_BULLET[1].split(" Held", 1)
    write_line(page, bullet, [("•  ", "helv"), (first, "helv")])
    write_line(page, bullet + 12.75, [(f"Held{rest}", "helv")], x=54.75)


def test_a_whole_qwen_entry_is_found_and_left_as_it_is(tmp_path: Path) -> None:
    doc = fitz.open()
    write_entry(doc.new_page(), 500.0, 512.0, 525.5)
    doc = reopened(doc, tmp_path / "cv.pdf")
    assert add_entry(doc[0], QWEN, LAST_ENTRY, fitz)  # would stop, finding no PATTERN_ENTRY, if it tried to add it
    doc.close()


def test_a_second_qwen_heading_stops_the_tool(tmp_path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    write_entry(page, 500.0, 512.0, 525.5)
    write_line(page, 600.0, [(QWEN_NAME, "hebo"), ("  |  ", "helv"), (QWEN_LABEL, "heit")])
    doc = reopened(doc, tmp_path / "cv.pdf")
    with pytest.raises(SystemExit, match=f"the {QWEN_NAME} entry's heading more than once \\(2 copies of the heading\\)"):
        add_entry(doc[0], QWEN, LAST_ENTRY, fitz)
    doc.close()


@pytest.mark.parametrize(
    ("heading", "tech", "bullet"),
    [(300.0, 500.0, 700.0), (500.0, 530.0, 543.5), (500.0, 512.0, 400.0), (512.0, 500.0, 525.5)],
    ids=["far apart", "tech line too far below", "bullet above", "tech line above the heading"],
)
def test_scattered_qwen_parts_stop_the_tool(tmp_path: Path, heading: float, tech: float, bullet: float) -> None:
    doc = fitz.open()
    write_entry(doc.new_page(), heading, tech, bullet)
    doc = reopened(doc, tmp_path / "cv.pdf")
    with pytest.raises(SystemExit, match=f"The {QWEN_NAME} entry's heading, tech line and bullet are on the page but are not one entry"):
        add_entry(doc[0], QWEN, LAST_ENTRY, fitz)
    doc.close()


def libraries_parts(page: fitz.Page, parts: dict[str, Entry], at: tuple[float, float, float] = (500.0, 512.0, 525.5)) -> None:
    """Each of the heading, tech line and bullet named in `parts`, in that entry's wording, as one entry's lines at `at`."""
    if "heading" in parts:
        write_line(page, at[0], [(parts["heading"].name, "hebo"), ("  |  ", "helv"), (parts["heading"].label, "heit")])
    if "tech line" in parts:
        write_line(page, at[1], [(parts["tech line"].tech, "heit")])
    if "bullet" in parts:
        first, *rest = choose(parts["bullet"].bullet, helv, [TEXT_EDGE - BULLET_X] * parts["bullet"].lines)
        write_line(page, at[2], [("•  ", "helv"), (first, "helv")])
        for i, line in enumerate(rest, 1):
            write_line(page, at[2] + i * 12.75, [(line, "helv")], x=BULLET_X)


OLD, NEW = LIBRARIES_BEFORE, LIBRARIES


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        ({"heading": OLD, "tech line": OLD}, f"only part of the {OLD.name} entry \\(found the heading, tech line; missing the bullet\\)"),
        ({"tech line": OLD, "bullet": OLD}, f"only part of the {OLD.name} entry \\(found the tech line, bullet; missing the heading\\)"),
        ({"heading": NEW, "tech line": OLD, "bullet": OLD}, f"only part of the {NEW.name} entry \\(found the heading; missing the tech line, bullet\\)"),
        ({"heading": OLD, "tech line": NEW, "bullet": OLD}, f"only part of the {NEW.name} entry \\(found the tech line; missing the heading, bullet\\)"),
        ({"heading": OLD, "tech line": OLD, "bullet": NEW}, f"only part of the {NEW.name} entry \\(found the bullet; missing the heading, tech line\\)"),
        ({"heading": OLD, "tech line": NEW, "bullet": NEW}, f"only part of the {NEW.name} entry \\(found the tech line, bullet; missing the heading\\)"),
        ({"heading": NEW, "tech line": NEW}, f"only part of the {NEW.name} entry \\(found the heading, tech line; missing the bullet\\)"),
    ],
    ids=["old without bullet", "old without heading", "new heading on old", "new tech line on old", "new bullet on old", "old heading on new", "new without bullet"],
)
def test_a_partial_or_mixed_libraries_entry_stops_the_tool(tmp_path: Path, parts: dict[str, Entry], message: str) -> None:
    doc = fitz.open()
    libraries_parts(doc.new_page(), parts)
    doc = reopened(doc, tmp_path / "cv.pdf")
    with pytest.raises(SystemExit, match=message):
        add_entry(doc[0], LIBRARIES, QWEN_NAME, fitz)
    doc.close()


@pytest.mark.parametrize("e", [OLD, NEW], ids=["old", "new"])
@pytest.mark.parametrize(
    "at", [(300.0, 500.0, 700.0), (500.0, 530.0, 543.5), (500.0, 512.0, 400.0)], ids=["far apart", "tech line too far below", "bullet above"],
)
def test_scattered_libraries_parts_stop_the_tool(tmp_path: Path, e: Entry, at: tuple[float, float, float]) -> None:
    doc = fitz.open()
    libraries_parts(doc.new_page(), dict.fromkeys(("heading", "tech line", "bullet"), e), at)
    doc = reopened(doc, tmp_path / "cv.pdf")
    with pytest.raises(SystemExit, match=f"The {re.escape(e.name)} entry's heading, tech line and bullet are on the page but are not one entry"):
        add_entry(doc[0], LIBRARIES, QWEN_NAME, fitz)
    doc.close()


def test_both_libraries_wordings_on_one_page_stop_the_tool(tmp_path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    libraries_parts(page, dict.fromkeys(("heading", "tech line", "bullet"), OLD), (300.0, 312.0, 325.5))
    libraries_parts(page, dict.fromkeys(("heading", "tech line", "bullet"), NEW))
    doc = reopened(doc, tmp_path / "cv.pdf")
    with pytest.raises(SystemExit, match=f"the {NEW.name} entry in more than one wording \\({NEW.name} \\| {NEW.label}, {OLD.name} \\| {OLD.label}\\)"):
        add_entry(doc[0], LIBRARIES, QWEN_NAME, fitz)
    doc.close()


@pytest.mark.parametrize("e", [OLD, NEW], ids=["old", "new"])
def test_a_second_libraries_heading_stops_the_tool(tmp_path: Path, e: Entry) -> None:
    doc = fitz.open()
    page = doc.new_page()
    libraries_parts(page, dict.fromkeys(("heading", "tech line", "bullet"), e))
    libraries_parts(page, {"heading": e}, (650.0, 0.0, 0.0))
    doc = reopened(doc, tmp_path / "cv.pdf")
    with pytest.raises(SystemExit, match=f"the {e.name} entry's heading more than once \\(2 copies of the heading\\)"):
        add_entry(doc[0], LIBRARIES, QWEN_NAME, fitz)
    doc.close()


def test_a_whole_new_libraries_entry_is_found_and_left_as_it_is(tmp_path: Path) -> None:
    doc = fitz.open()
    libraries_parts(doc.new_page(), dict.fromkeys(("heading", "tech line", "bullet"), NEW))
    doc = reopened(doc, tmp_path / "cv.pdf")
    assert add_entry(doc[0], LIBRARIES, QWEN_NAME, fitz)  # would stop, finding no PATTERN_ENTRY, if it tried to add or rewrite it
    doc.close()


def moved(rect: fitz.Rect, dy: float) -> tuple[float, ...]:
    return tuple(round(v, 2) for v in rect + (0, dy, 0, dy))


def page_with_links(path: Path, annotate: Callable[[fitz.Page], object] | None = None) -> fitz.Document:
    """A page with a line of text and a link above y = 200 and below it, and optionally an annotation."""
    doc = fitz.open()
    page = doc.new_page()
    for y, name in ((100, "above"), (300, "below")):
        page.insert_text((50, y), name, fontname="helv", fontsize=10)
        page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(50, y - 10, 80, y + 2), "uri": f"https://example.com/{name}"})
    if annotate:
        annotate(page)
    return reopened(doc, path)


def test_links_and_annotations_in_a_moved_part_move_with_it(tmp_path: Path) -> None:
    doc = page_with_links(tmp_path / "cv.pdf", lambda page: (page.add_text_annot((200, 300), "moves"), page.add_text_annot((200, 100), "stays")))
    page = doc[0]
    links, notes = {link["uri"]: link["from"] for link in page.get_links()}, {a.info["content"]: a.rect for a in page.annots()}
    shift_down(page, 200, 30, fitz)
    shift_down(page, 250, 20, fitz)  # a second move of the same page object, as page 2 gets one per new entry, sees the moved link
    doc = reopened(doc, tmp_path / "moved.pdf")
    page = doc[0]
    assert {link["uri"]: moved(link["from"], 0) for link in page.get_links()} == {
        "https://example.com/above": moved(links["https://example.com/above"], 0),
        "https://example.com/below": moved(links["https://example.com/below"], 50),
    }
    assert {a.info["content"]: moved(a.rect, 0) for a in page.annots()} == {"moves": moved(notes["moves"], 50), "stays": moved(notes["stays"], 0)}
    assert [(s["text"], s["origin"][1]) for s in page_spans(page)] == [("above", 100), ("below", 350)]
    doc.close()


@pytest.mark.parametrize(
    ("annotate", "message"),
    [
        (lambda page: page.add_rect_annot(fitz.Rect(200, 290, 240, 310)), "A Square annotation .* moves down"),
        (lambda page: page.add_freetext_annot(fitz.Rect(200, 290, 300, 310), "note"), "A FreeText annotation .* moves down"),
        (lambda page: page.add_highlight_annot(fitz.Rect(50, 290, 80, 302)), "A Highlight annotation .* moves down"),
        (lambda page: page.add_text_annot((200, 190), "note"), "A Text annotation .* crosses a cut"),
        (lambda page: page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(100, 190, 140, 210), "uri": "https://example.com/"}), "A link .* crosses a cut"),
    ],
    ids=["square", "free text", "highlight", "note across the cut", "link across the cut"],
)
def test_an_annotation_that_cannot_move_stops_the_tool_before_the_page_changes(tmp_path: Path, annotate: Callable[[fitz.Page], object], message: str) -> None:
    doc = page_with_links(tmp_path / "cv.pdf", annotate)
    page = doc[0]
    before = (page.get_links(), [a.rect for a in page.annots()], page.read_contents())
    with pytest.raises(SystemExit, match=message):
        shift_down(page, 200, 30, fitz)
    assert (page.get_links(), [a.rect for a in page.annots()], page.read_contents()) == before
    doc.close()


def helv(text: str) -> float:
    return fitz.get_text_length(text, fontname="helv", fontsize=9.6)  # the CV's body text: 9.6 pt Helvetica


SUMMARY_X, VALUE_X, BULLET_X = 42.75, 136.75, 54.75  # where the summary, the skills values and the project bullets start


def test_the_new_page_one_wording_is_the_checked_wording() -> None:
    rows = {label: (old, new) for label, old, new in SKILL_ROWS}
    assert rows["Languages"][1] == ("Python, SQL, R, JavaScript, TypeScript, Rust, Go",)
    assert rows[ML_AI][1][0] == (
        "scikit-learn, TensorFlow, Keras, PyTorch, XGBoost, LightGBM, CatBoost, Optuna, SHAP, Deep Learning, Reinforcement Learning (GRPO), "
        "LLM applications (Ollama, prompt design, RAG, text to SQL, tool calling, multi agent workflows), LLM fine tuning (LoRA, QLoRA, Unsloth, TRL, PEFT), "
        "GGUF, MCP servers"
    )
    assert ML_AI_NEW[1] == ML_AI_NEW[0].replace(", multi agent workflows", "") and ML_AI_NEW[2] == ML_AI_NEW[1].replace(", GGUF, MCP servers", "")
    assert rows["Data & MLOps"][1] == (
        "Pandas, NumPy, SciPy, Streamlit, Gradio, Plotly, Matplotlib, Seaborn, MLflow (tracking, model registry, serving), Docker, GitHub Actions, "
        "Hugging Face Spaces, Tableau, Google Drive API",
    )
    assert rows["Tools"][1] == ("Git, GitHub, Jupyter Notebook, Google Colab, Hugging Face Hub, Streamlit Cloud, uv, Claude Code, Codex",)
    assert rows["Web & Databases"][1] == (rows["Web & Databases"][0],)
    assert SUMMARY_TAIL == (
        "Python, scikit-learn, PyTorch, TensorFlow, MLflow, Streamlit, Docker and GitHub Actions. Publishes open source ML libraries on PyPI, including the "
        "optimrl GRPO reinforcement learning library, and released a fine tuned tutoring LLM on Hugging Face. DataCamp certified AI Engineer for Data Scientists.",
        "Python, scikit-learn, PyTorch, TensorFlow, MLflow, Streamlit, Docker and GitHub Actions. Publishes the optimrl GRPO reinforcement learning library "
        "on PyPI. DataCamp certified AI Engineer for Data Scientists.",
    )
    assert (EDUCATION_OLD, EDUCATION_NEW) == ("Master of Education in Science", "Master of Education")
    for text in (*SUMMARY_TAIL, *ML_AI_NEW, *(new for _, _, news in SKILL_ROWS for new in news)):
        assert "Kaggle" not in text and "—" not in text


OLD_LIBRARIES_BULLET = (
    "optimrl: critic free GRPO reinforcement learning with group relative advantages, clipped policy updates and KL regularisation. "
    "StatClean and outlier-cleaner: statistical outlier detection."
)
APPROVED_NETWORKX = "Merged documentation contribution to NetworkX (minimum_cut sink-reachability partition), PR #9074."
LIBRARIES_CANDIDATES = (  # as written on the page, preferred first
    f"{OLD_LIBRARIES_BULLET} marimo-ipynb: read-only Jupyter notebook previews for marimo. {APPROVED_NETWORKX}",
    f"{OLD_LIBRARIES_BULLET} marimo-ipynb: read-only notebook previews for marimo. {APPROVED_NETWORKX}",
    f"{OLD_LIBRARIES_BULLET} {APPROVED_NETWORKX}",
)


def plain(text: str) -> str:
    return text.replace(NBSP, " ")


def test_the_new_project_entries_are_the_checked_wording() -> None:
    assert (LIBRARIES.name, LIBRARIES.label, LIBRARIES.tech) == (
        "Open Source Libraries", "PyPI and NetworkX", "Python, PyTorch, NumPy, SciPy, NetworkX, marimo, GitHub Actions",
    )
    assert tuple(plain(text) for text in LIBRARIES.bullet) == LIBRARIES_CANDIDATES and LIBRARIES.lines == 4
    assert NETWORKX == APPROVED_NETWORKX and all(APPROVED_NETWORKX in plain(text) for text in LIBRARIES.bullet)  # the approved sentence, unchanged
    assert LIBRARIES.previous_tech == () and LIBRARIES.previous == (LIBRARIES_BEFORE,)
    # The committed CV's entry, with the tech line of an earlier run before it, is recognised and rewritten.
    assert (LIBRARIES_BEFORE.name, LIBRARIES_BEFORE.label, LIBRARIES_BEFORE.tech) == ("Open Source ML Libraries", "PyPI", "Python, PyTorch, NumPy, SciPy, GitHub Actions")
    assert LIBRARIES_BEFORE.bullet == (LIBRARIES_BULLET,) == (OLD_LIBRARIES_BULLET,) and LIBRARIES_BEFORE.lines == 2
    assert LIBRARIES_BEFORE.previous_tech == ("Python, PyTorch, scikit-learn, SHAP, GitHub Actions",)
    # Every candidate names only libraries whose stack the tech line lists.
    assert all(name not in text for text in (LIBRARIES.tech, *LIBRARIES.bullet) for name in ("scikit-learn", "SHAP", "ml-review"))
    for text in (LIBRARIES.label, LIBRARIES.tech, *LIBRARIES.bullet):
        assert "\u2014" not in text and "Kaggle" not in text
    assert (AGENT_TRIO.name, AGENT_TRIO.label, AGENT_TRIO.tech) == ("Agent Trio, AI Event Planner", "Hackathon", "Next.js, TypeScript, Zod, LLM agents, Vercel")
    assert AGENT_TRIO.bullet == (
        "Three LLM agents plan an event, build its schedule, budget and checklist, and critique it; code checks override the models on budget totals, "
        "time clashes and deadlines. Zod validated JSON output, tested with mocked model calls.",
    )
    assert [(e.name, after, optional) for e, after, optional in NEW_ENTRIES] == [
        (QWEN_NAME, LAST_ENTRY, False), (LIBRARIES.name, QWEN_NAME, False), (AGENT_TRIO.name, LIBRARIES.name, True),
    ]


def fits(lines: list[str], x: float) -> bool:
    return all(x + helv(line) <= TEXT_EDGE for line in lines)


def test_each_page_one_wording_fits_its_lines_in_real_text_widths() -> None:
    summary_width, value_width = TEXT_EDGE - SUMMARY_X, TEXT_EDGE - VALUE_X
    full, short = (choose((text,), helv, [summary_width] * 6) for text in SUMMARY_TAIL)
    assert len(full) == 3 and len(short) == 2 and fits(full, SUMMARY_X) and fits(short, SUMMARY_X)
    assert full[0].endswith("Publishes open source ML") and short[1].startswith("reinforcement learning library on PyPI.")
    # Given the summary's two lines, choose falls back to the shorter sentence; given three, it keeps the longer one.
    assert choose(SUMMARY_TAIL, helv, [summary_width] * 2) == short and choose(SUMMARY_TAIL, helv, [summary_width] * 3) == full
    lines = {(label, i): choose((text,), helv, [value_width] * 6) for label, _, news in SKILL_ROWS for i, text in enumerate(news)}
    assert {key: len(found) for key, found in lines.items()} == {
        ("Languages", 0): 1, (ML_AI, 0): 4, (ML_AI, 1): 3, (ML_AI, 2): 3, ("Data & MLOps", 0): 2, ("Web & Databases", 0): 1, ("Tools", 0): 2,
    }
    assert all(fits(found, VALUE_X) for found in lines.values())


def test_each_new_entry_bullet_fits_its_lines_in_real_text_widths() -> None:
    width = TEXT_EDGE - BULLET_X
    libraries = choose(LIBRARIES.bullet, helv, [width] * LIBRARIES.lines)
    assert " ".join(libraries) == LIBRARIES_CANDIDATES[0] and len(libraries) == 4 and fits(libraries, BULLET_X)  # the preferred wording
    assert libraries[-1] == "PR #9074."  # the pull request number stays beside "PR"
    each = [choose((text,), helv, [width] * LIBRARIES.lines) for text in LIBRARIES.bullet]
    assert [len(lines) for lines in each] == [4, 3, 3] and all(fits(lines, BULLET_X) for lines in each)
    assert [" ".join(lines) for lines in each] == list(LIBRARIES_CANDIDATES)
    # With fewer lines, choose falls back in order: three lines take the shorter marimo-ipynb wording, two none of them.
    assert " ".join(choose(LIBRARIES.bullet, helv, [width] * 3)) == LIBRARIES_CANDIDATES[1]
    with pytest.raises(SystemExit, match="shorten"):
        choose(LIBRARIES.bullet, helv, [width] * 2)
    old = choose(LIBRARIES_BEFORE.bullet, helv, [width] * LIBRARIES_BEFORE.lines)
    assert len(old) == 2 and fits(old, BULLET_X)
    agent = choose(AGENT_TRIO.bullet, helv, [width] * AGENT_TRIO.lines)
    assert len(agent) == 2 and fits(agent, BULLET_X)
    for tech in (LIBRARIES.tech, LIBRARIES_BEFORE.tech, *LIBRARIES_BEFORE.previous_tech, AGENT_TRIO.tech):
        assert 42.75 + fitz.get_text_length(tech, fontname="heit", fontsize=8.5) <= TEXT_EDGE


OLD_LINES = {"summary": 2, "Languages": 1, ML_AI: 2, "Data & MLOps": 2, "Web & Databases": 1, "Tools": 1}  # in the CV before these edits


@pytest.mark.parametrize(("spare", "step"), [(4, 0), (3, 1), (2, 2)])
def test_page_one_falls_back_in_order_until_its_lines_fit(spare: int, step: int) -> None:
    plan = plan_page_one(helv, TEXT_EDGE - SUMMARY_X, TEXT_EDGE - VALUE_X, OLD_LINES, spare)
    (summary_at, ml_at), fallback = PAGE_ONE_STEPS[step]
    assert plan.fallback == fallback and plan.extra == spare
    assert " ".join(plan.summary) == SUMMARY_TAIL[summary_at] and " ".join(plan.rows[ML_AI]) == ML_AI_NEW[ml_at]


def test_page_one_stops_when_even_the_last_fallback_does_not_fit() -> None:
    with pytest.raises(SystemExit, match="more than 1 extra lines"):
        plan_page_one(helv, TEXT_EDGE - SUMMARY_X, TEXT_EDGE - VALUE_X, OLD_LINES, 1)


def test_the_degree_label_is_replaced_and_the_date_drawn_after_it(tmp_path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    write_line(page, 600.75, [("Asia e-University", "hebo"), ("  |  ", "helv"), (EDUCATION_OLD, "heit")])
    page.insert_text((464.9, 600.75), "May 2014 to Oct 2016", fontname="helv", fontsize=9.0)
    doc = reopened(doc, tmp_path / "cv.pdf")
    replace_span(doc[0], EDUCATION_OLD, EDUCATION_NEW, fitz)
    replace_span(doc[0], EDUCATION_OLD, EDUCATION_NEW, fitz)  # a second run finds the new label and changes nothing
    doc = reopened(doc, tmp_path / "edited.pdf")
    assert words(doc[0].get_text(sort=False)) == "Asia e-University | Master of Education May 2014 to Oct 2016"
    with pytest.raises(SystemExit, match="Expected one span"):
        replace_span(doc[0], "Bachelor of Science", "Bachelor", fitz)
    doc.close()


def word(x0: float, top: float, x1: float, text: str) -> tuple:
    return (x0, top, x1, top + 9.6, text, 0, 0, 0)


def test_line_numbers_count_lines_from_the_top_and_keep_a_line_together() -> None:
    found = [word(54.75, 100, 80, "b"), word(42.75, 80, 50, "a"), word(90, 100.7, 120, "c")]  # c's box ends 0.7 pt lower, as a bold span's does
    assert line_numbers(found) == [1, 0, 1]


def test_regions_join_bands_drawn_in_order_and_split_a_bullet_drawn_after_its_text() -> None:
    cut = [(0, 50), (50, 70), (70, 90), (90, 842)]
    drawn = [
        word(42.75, 40, 100, "Heading"),
        word(54.75, 60, 100, "Instruct"), word(110, 60, 150, "cohorts"), word(44.75, 60, 48, "•"),  # the bullet after its line
        word(54.75, 80, 100, "score."),
    ]
    assert regions(cut, drawn, 595) == [(0, 0, 595, 50), (0, 50, 51.375, 70), (51.375, 50, 595, 70), (0, 70, 595, 842)]
    assert regions(cut, [drawn[0], drawn[4], *drawn[1:4]], 595)[0] == (0, 0, 595, 50)  # a band below drawn first ends the band above


CV = REPO_DIR / "apps/web/public/subashanan-nair-cv.pdf"
ORIGINAL_CV = Path(__file__).parent / "fixtures/cv-before-profile-fixes.pdf"  # the CV on main before these edits


def words(text: str) -> str:
    return " ".join(text.split())


def page_texts(path: Path) -> list[str]:
    with fitz.open(path) as doc:
        return [words(page.get_text(sort=True)) for page in doc]


def run(source: Path, target: Path) -> None:
    main([str(source), str(target), "--png-dir", str(target.parent / "png")])


def baselines(path: Path, starts: list[str]) -> list[float]:
    """The baseline on page 2 of the one line starting with each of `starts`."""
    with fitz.open(path) as doc:
        lines = [(line[0]["origin"][1], line_text(line)) for line in span_lines(page_spans(doc[1]))]
    found = [[y for y, text in lines if text.startswith(start)] for start in starts]
    assert all(len(ys) == 1 for ys in found), dict(zip(starts, found, strict=True))
    return [ys[0] for ys in found]


def visual_order(page: fitz.Page) -> list[tuple]:
    """The page's words sorted by where they are, apart from the tool's own line grouping: by the baseline of the text
    line holding each (the one its box overlaps most), rounded, then left to right."""
    lines = [(fitz.Rect(line["bbox"]), line["spans"][0]["origin"][1]) for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])]

    def baseline(w: tuple) -> float:
        return max(lines, key=lambda line: (line[0] & fitz.Rect(w[:4])).get_area())[1]

    return sorted((w[:5] for w in page.get_text("words")), key=lambda w: (round(baseline(w)), w[0]))


def reads_top_to_bottom(page: fitz.Page) -> bool:
    """Whether the words, in the order drawn, are the page's words in visual order: top to bottom, left to right on a line."""
    return [w[:5] for w in page.get_text("words", sort=False)] == visual_order(page)


def test_a_line_drawn_right_to_left_is_redrawn_left_to_right(tmp_path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 100), "top", fontname="helv", fontsize=10)
    for x, text in ((300, "right"), (50, "left")):  # one line, its right word drawn first, as a bullet glyph drawn after its text
        page.insert_text((x, 400), text, fontname="helv", fontsize=10)
    doc = reopened(doc, tmp_path / "cv.pdf")
    page = doc[0]
    assert [w[4] for w in page.get_text("words", sort=False)] == ["top", "right", "left"]
    assert not in_reading_order(page) and not reads_top_to_bottom(page)
    look = page.get_pixmap(dpi=110).samples
    put_in_reading_order(page, fitz)
    doc = reopened(doc, tmp_path / "ordered.pdf")
    page = doc[0]
    assert [w[4] for w in page.get_text("words", sort=False)] == ["top", "left", "right"]
    assert in_reading_order(page) and reads_top_to_bottom(page)
    assert page.get_pixmap(dpi=110).samples == look
    doc.close()


def overlapping_lines(page: fitz.Page) -> list[tuple[str, str]]:
    """Pairs of text lines whose boxes overlap by more than 1 pt vertically while overlapping horizontally."""
    boxes = [
        (fitz.Rect(line["bbox"]), "".join(s["text"] for s in line["spans"]))
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        if "".join(s["text"] for s in line["spans"]).strip()
    ]
    return [
        (a[1], b[1])
        for i, a in enumerate(boxes)
        for b in boxes[i + 1 :]
        if min(a[0].x1, b[0].x1) - max(a[0].x0, b[0].x0) > 0.5 and min(a[0].y1, b[0].y1) - max(a[0].y0, b[0].y0) > 1
    ]


def last_bottom(page: fitz.Page) -> float:
    return max(s["bbox"][3] for s in page_spans(page) if s["text"].strip())


def entry_text(e: Entry) -> str:
    """The entry as page_texts reads it, with the bullet wording that fits."""
    return words(f"{e.name} | {e.label} {e.tech} • {' '.join(choose(e.bullet, helv, [TEXT_EDGE - BULLET_X] * e.lines))}")


def test_the_tool_makes_the_profile_fixes_to_the_original_cv(tmp_path: Path) -> None:
    source = Path(shutil.copy(ORIGINAL_CV, tmp_path / "cv.pdf"))
    run(source, tmp_path / "once.pdf")
    run(tmp_path / "once.pdf", tmp_path / "twice.pdf")

    before = page_texts(ORIGINAL_CV)
    first, second = after = page_texts(tmp_path / "once.pdf")
    assert "Kaggle Top 100 competitor" in before[0] and KAGGLE_CERT in before[1] and EDUCATION_OLD in before[1]  # the fixture is the original
    assert page_texts(tmp_path / "twice.pdf") == after
    assert page_texts(CV) == after  # the committed CV is this tool's output
    for text in after:
        assert "Kaggle" not in text and "Top 100" not in text

    # Page 1: the summary from line 5 and the skills rows change, in the wording that fits (two fallbacks), and nothing else.
    expected = before[0].replace(" ".join(SUMMARY_OLD), SUMMARY_TAIL[1])
    for label, old, new in SKILL_ROWS:
        assert f"{label} {old}" in expected
        expected = expected.replace(f"{label} {old}", f"{label} {new[1 if label == ML_AI else 0]}")
    assert first == expected
    assert "multi agent workflows" not in first and "GGUF, MCP servers" in first and "Hugging Face." not in first

    # Page 2: the entries above stay as they were, the Qwen and libraries entries follow them, Agent Trio is left out
    # for want of room, and the sections below follow, with the Kaggle certification gone and the degree renamed.
    above, below = before[1].split(" EDUCATION ")
    kept, kaggle = below.split(f" {KAGGLE_CERT} ")
    assert kept.endswith(f"{CERT_ANCHOR} Dec 2021") and kaggle == "| Top 100 placement in a global machine learning competition"
    assert second == f"{above} {entry_text(QWEN)} {entry_text(LIBRARIES)} EDUCATION {kept.replace(EDUCATION_OLD, EDUCATION_NEW)}"
    assert EDUCATION_NEW in second and EDUCATION_OLD not in second and AGENT_TRIO.name not in second
    assert all(second.count(text) == 1 for text in (QWEN_NAME, LIBRARIES.name, "EDUCATION", "CERTIFICATIONS", "Asia e-University", CERT_ANCHOR))
    assert second.index(QWEN_NAME) < second.index(LIBRARIES.name) < second.index("EDUCATION") < second.index("CERTIFICATIONS")

    # The sections below move down together, by the two entries' height, and keep their gap below the last entry.
    unmoved = ["Exam Guard, Exam Monitoring App", "Documentation MCP Server"]
    moved = ["EDUCATION", "Asia e-University", "Universiti Tun Abdul Razak", "CERTIFICATIONS", "DataCamp", "Certificate ID", "Coursera", "Google for Education"]
    old, new = baselines(ORIGINAL_CV, unmoved + moved), baselines(tmp_path / "once.pdf", [*unmoved, QWEN_NAME, LIBRARIES.name, *moved])
    libraries_heading = new.pop(len(unmoved) + 1)
    new.pop(len(unmoved))
    shifts = [round(b - a, 2) for a, b in zip(old, new, strict=True)]
    assert shifts == [0] * len(unmoved) + [136.5] * len(moved)  # Qwen with a two line bullet (55.5), libraries with a four line one (81)
    # The libraries entry is two bullet lines taller than Documentation MCP Server, which has a two line bullet.
    assert round(new[len(unmoved)] - libraries_heading, 2) == round(old[len(unmoved)] - old[len(unmoved) - 1] + 2 * LINE_PITCH, 2)

    with fitz.open(tmp_path / "once.pdf") as doc, fitz.open(ORIGINAL_CV) as original, fitz.open(tmp_path / "twice.pdf") as again:
        assert len(doc) == 2 and len(again) == 2
        assert [(link["uri"], link["from"]) for link in doc[0].get_links()] == [(link["uri"], link["from"]) for link in original[0].get_links()]
        for page, was, rerun in zip(doc, original, again, strict=True):
            assert last_bottom(page) <= PAGE_FLOOR
            assert overlapping_lines(page) == []
            assert reads_top_to_bottom(page) and reads_top_to_bottom(rerun) and in_reading_order(page)
            assert len(page.get_drawings()) == len(was.get_drawings())  # the section rules and link underlines, each once
        assert lowest(doc[1]) + 55.5 > PAGE_FLOOR  # why Agent Trio was left out
        assert round(last_bottom(doc[0]) - last_bottom(original[0]), 2) == 2 * LINE_PITCH
    assert (tmp_path / "once.pdf").stat().st_size < 250_000
    assert sorted(p.name for p in (tmp_path / "png").glob("once-*.png")) == ["once-after-p1.png", "once-after-p2.png", "once-before-p1.png", "once-before-p2.png"]


def test_the_tool_leaves_the_repo_cv_as_it_is(tmp_path: Path) -> None:
    run(Path(shutil.copy(CV, tmp_path / "cv.pdf")), tmp_path / "again.pdf")
    assert page_texts(tmp_path / "again.pdf") == page_texts(CV)
    with fitz.open(CV) as doc:
        assert all(reads_top_to_bottom(page) for page in doc)


def with_libraries(monkeypatch: pytest.MonkeyPatch, libraries: Entry) -> None:
    """Make the tool add `libraries` in place of LIBRARIES, and Agent Trio after it, as an earlier version of it did."""
    import tools.update_cv as tool

    monkeypatch.setattr(tool, "NEW_ENTRIES", tuple(
        (libraries if e is LIBRARIES else e, libraries.name if after == LIBRARIES.name else after, optional) for e, after, optional in NEW_ENTRIES
    ))


EARLIER_LIBRARIES = {  # the libraries entry as earlier versions of the tool wrote it
    "committed": replace(LIBRARIES_BEFORE, previous_tech=()),
    "earlier tech line": replace(LIBRARIES_BEFORE, tech=LIBRARIES_BEFORE.previous_tech[0], previous_tech=()),
}


def embedded(page: fitz.Page) -> set[str]:
    return {font[3] for font in page.get_fonts() if font[1] != "n/a"}


@pytest.mark.parametrize("state", EARLIER_LIBRARIES)
def test_the_tool_rewrites_an_earlier_libraries_entry_to_the_fresh_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str) -> None:
    old = EARLIER_LIBRARIES[state]
    with monkeypatch.context() as patch:
        with_libraries(patch, old)
        run(Path(shutil.copy(ORIGINAL_CV, tmp_path / "cv.pdf")), tmp_path / "earlier.pdf")
    earlier = page_texts(tmp_path / "earlier.pdf")
    assert entry_text(old) in earlier[1] and LIBRARIES.name not in earlier[1]
    run(tmp_path / "earlier.pdf", tmp_path / "once.pdf")
    run(tmp_path / "once.pdf", tmp_path / "twice.pdf")
    run(ORIGINAL_CV, tmp_path / "fresh.pdf")
    first = page_texts(tmp_path / "once.pdf")
    assert first == page_texts(tmp_path / "fresh.pdf") == page_texts(tmp_path / "twice.pdf") == page_texts(CV)
    assert first == [earlier[0], earlier[1].replace(entry_text(old), entry_text(LIBRARIES))]

    # The entries above stay; the libraries heading keeps its place; what is below moves down two bullet lines, to
    # where the fresh run put it.
    kept, below = ["Exam Guard, Exam Monitoring App", "Documentation MCP Server", QWEN_NAME], ["EDUCATION", "Asia e-University", "CERTIFICATIONS", "Google for Education"]
    was, now = baselines(tmp_path / "earlier.pdf", [*kept, old.name, *below]), baselines(tmp_path / "once.pdf", [*kept, LIBRARIES.name, *below])
    assert [round(b - a, 2) for a, b in zip(was, now, strict=True)] == [0] * (len(kept) + 1) + [2 * LINE_PITCH] * len(below)
    assert now == baselines(tmp_path / "fresh.pdf", [*kept, LIBRARIES.name, *below]) == baselines(tmp_path / "twice.pdf", [*kept, LIBRARIES.name, *below])

    with fitz.open(tmp_path / "once.pdf") as doc, fitz.open(tmp_path / "earlier.pdf") as before:
        assert len(doc) == 2
        assert doc[0].read_contents() == before[0].read_contents()  # page 1 is left as it is
        assert doc[0].get_pixmap(dpi=110).samples == before[0].get_pixmap(dpi=110).samples
        for page, was_page in zip(doc, before, strict=True):
            assert last_bottom(page) <= PAGE_FLOOR
            assert overlapping_lines(page) == []
            assert reads_top_to_bottom(page) and in_reading_order(page)
            assert len(page.get_drawings()) == len(was_page.get_drawings())
            assert [(link["uri"], link["from"]) for link in page.get_links()] == [(link["uri"], link["from"]) for link in was_page.get_links()]
            assert embedded(was_page) <= embedded(page)  # the embedded fonts are kept
        assert round(last_bottom(doc[1]) - last_bottom(before[1]), 2) == 2 * LINE_PITCH
    assert (tmp_path / "once.pdf").stat().st_size < 250_000


@pytest.mark.parametrize(
    "libraries",
    [replace(LIBRARIES, tech="Python, PyTorch, GitHub Actions", previous=()), replace(LIBRARIES_BEFORE, tech="Python, PyTorch, GitHub Actions", previous_tech=())],
    ids=["new wording", "old wording"],
)
def test_the_tool_stops_on_a_libraries_tech_line_it_does_not_know(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, libraries: Entry) -> None:
    with monkeypatch.context() as patch:
        with_libraries(patch, libraries)
        run(Path(shutil.copy(ORIGINAL_CV, tmp_path / "cv.pdf")), tmp_path / "other.pdf")
    with pytest.raises(SystemExit, match=f"only part of the {libraries.name} entry"):
        run(tmp_path / "other.pdf", tmp_path / "out.pdf")
    assert not (tmp_path / "out.pdf").exists()


def committed_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A copy of the committed CV: the original with the "Open Source ML Libraries | PyPI" entry an earlier run added."""
    with monkeypatch.context() as patch:
        with_libraries(patch, EARLIER_LIBRARIES["committed"])
        run(Path(shutil.copy(ORIGINAL_CV, tmp_path / "cv.pdf")), tmp_path / "committed.pdf")
    return tmp_path / "committed.pdf"


NOTE = "Note: more packages are listed on GitHub."
NOTES = {  # how far below the old bullet's last line the note sits, the page moved down to make room; and its glyph
    "bulleted note right below": (LINE_PITCH, "•"),
    "note further below": (LINE_GAP + 2, ""),
}


@pytest.mark.parametrize("note", NOTES)
def test_a_note_between_the_old_libraries_bullet_and_the_next_section_is_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, note: str) -> None:
    gap, glyph = NOTES[note]
    committed = committed_state(tmp_path, monkeypatch)
    old = EARLIER_LIBRARIES["committed"]
    last_line = choose(old.bullet, helv, [TEXT_EDGE - BULLET_X] * old.lines)[-1]
    with fitz.open(committed) as doc:
        page = doc[1]
        y = baselines(committed, [last_line])[0]
        shift_down(page, y + 5, gap, fitz)  # between the bullet's last line and EDUCATION
        if glyph:  # in the CV's own bullet glyph's font and place: a base-14 one reads as "·" once the page is moved
            dot = next(s for s in page_spans(page) if s["text"].strip() == glyph and abs(s["origin"][1] - y + LINE_PITCH) < 0.5)
            insert_span(page, (dot["origin"][0], y + gap), dot["text"], style_of(dot), fitz)
        write_line(page, y + gap, [(NOTE, "helv")], x=BULLET_X)
        doc.save(tmp_path / "noted.pdf")
    noted = page_texts(tmp_path / "noted.pdf")
    assert words(f"{entry_text(old)} {glyph} {NOTE} EDUCATION") in noted[1]
    run(tmp_path / "noted.pdf", tmp_path / "once.pdf")
    run(tmp_path / "once.pdf", tmp_path / "twice.pdf")

    first = page_texts(tmp_path / "once.pdf")
    assert first == page_texts(tmp_path / "twice.pdf") == [noted[0], noted[1].replace(entry_text(old), entry_text(LIBRARIES))]
    assert first[1].count(NOTE) == 1
    # The note and everything below it move down the two lines the bullet gains, the note keeping its gap below it.
    below = [words(f"{glyph} {NOTE}"), "EDUCATION", "Asia e-University", "CERTIFICATIONS", "Google for Education"]
    was, now = baselines(tmp_path / "noted.pdf", [old.name, *below]), baselines(tmp_path / "once.pdf", [LIBRARIES.name, *below])
    assert [round(b - a, 2) for a, b in zip(was, now, strict=True)] == [0] + [2 * LINE_PITCH] * len(below)
    last = choose(LIBRARIES.bullet, helv, [TEXT_EDGE - BULLET_X] * LIBRARIES.lines)[-1]
    assert round(now[1] - baselines(tmp_path / "once.pdf", [last])[0], 2) == round(gap, 2)
    with fitz.open(tmp_path / "once.pdf") as doc:
        assert last_bottom(doc[1]) <= PAGE_FLOOR and overlapping_lines(doc[1]) == [] and reads_top_to_bottom(doc[1])


def test_a_plain_line_right_below_the_old_libraries_bullet_stops_the_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read as more of the bullet, which then is not the old wording: the tool stops rather than guess where it ends."""
    committed = committed_state(tmp_path, monkeypatch)
    old = EARLIER_LIBRARIES["committed"]
    with fitz.open(committed) as doc:
        y = baselines(committed, [choose(old.bullet, helv, [TEXT_EDGE - BULLET_X] * old.lines)[-1]])[0]
        shift_down(doc[1], y + 5, LINE_PITCH, fitz)
        write_line(doc[1], y + LINE_PITCH, [(NOTE, "helv")], x=BULLET_X)
        doc.save(tmp_path / "noted.pdf")
    with pytest.raises(SystemExit, match=f"only part of the {old.name} entry \\(found the heading, tech line; missing the bullet\\)"):
        run(tmp_path / "noted.pdf", tmp_path / "out.pdf")
    assert not (tmp_path / "out.pdf").exists()


PYPI = "https://pypi.org/project/optimrl/"


def heading_spans(page: fitz.Page, name: str) -> list[dict]:
    """The name, separator and label of the heading starting with `name`."""
    spans = [s for s in page_spans(page) if s["text"].strip()]
    y = next(s["origin"][1] for s in spans if s["text"] == name)
    found = sorted((s for s in spans if abs(s["origin"][1] - y) < 0.5), key=lambda s: s["origin"][0])
    assert [s["text"].strip() for s in found[1:2]] == ["|"] and len(found) == 3
    return found


@pytest.mark.parametrize(("first", "last"), [(0, 0), (0, 2), (2, 2)], ids=["name", "whole heading", "label"])
def test_a_link_on_the_old_libraries_heading_moves_to_the_new_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: int, last: int) -> None:
    committed = committed_state(tmp_path, monkeypatch)
    old = EARLIER_LIBRARIES["committed"]
    with fitz.open(committed) as doc:
        page = doc[1]
        parts = heading_spans(page, old.name)
        page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(parts[first]["bbox"]) | fitz.Rect(parts[last]["bbox"]), "uri": PYPI})
        doc.save(tmp_path / "linked.pdf")
    run(tmp_path / "linked.pdf", tmp_path / "once.pdf")
    run(tmp_path / "once.pdf", tmp_path / "twice.pdf")
    assert page_texts(tmp_path / "once.pdf") == page_texts(tmp_path / "twice.pdf") == page_texts(CV)  # the rewrite is as without the link

    for path in (tmp_path / "once.pdf", tmp_path / "twice.pdf"):
        with fitz.open(path) as doc, fitz.open(committed) as before:
            parts = heading_spans(doc[1], LIBRARIES.name)
            want = fitz.Rect(parts[first]["bbox"]) | fitz.Rect(parts[last]["bbox"])
            (link,) = doc[1].get_links()
            assert link["kind"] == fitz.LINK_URI and link["uri"] == PYPI
            assert all(abs(a - b) < 0.5 for a, b in zip(link["from"], want, strict=True)), (link["from"], want)
            assert doc[0].get_links() == before[0].get_links()


def libraries_link(part: str) -> Callable[[fitz.Page], fitz.Rect]:
    """Where to put a link on the old libraries entry: over part of its name, its tech line or a word of its bullet."""
    def at(page: fitz.Page) -> fitz.Rect:
        old = EARLIER_LIBRARIES["committed"]
        if part == "part of the name":
            name = fitz.Rect(heading_spans(page, old.name)[0]["bbox"])
            return fitz.Rect(name.x0, name.y0, name.x0 + 20, name.y1)
        text = old.tech if part == "tech line" else "StatClean"
        (rect,) = page.search_for(text)
        return rect
    return at


@pytest.mark.parametrize(
    ("part", "message"),
    [
        ("part of the name", "covers only part of 'Open Source ML Libraries''s heading \\('Open Source ML Libraries'\\)"),
        ("tech line", "is over 'Open Source ML Libraries''s tech line or bullet"),
        ("bullet", "is over 'Open Source ML Libraries''s tech line or bullet"),
    ],
)
def test_a_link_with_no_place_in_the_new_libraries_entry_stops_the_tool_before_the_page_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, part: str, message: str,
) -> None:
    committed = committed_state(tmp_path, monkeypatch)
    with fitz.open(committed) as doc:
        doc[1].insert_link({"kind": fitz.LINK_URI, "from": libraries_link(part)(doc[1]), "uri": PYPI})
        doc.save(tmp_path / "linked.pdf")
    with pytest.raises(SystemExit, match=f"A link at .* \\(to '{re.escape(PYPI)}'\\) {message}"):
        run(tmp_path / "linked.pdf", tmp_path / "out.pdf")
    assert not (tmp_path / "out.pdf").exists()
    doc = fitz.open(tmp_path / "linked.pdf")
    page = doc[1]
    before = (page.get_links(), page.read_contents())
    with pytest.raises(SystemExit, match=message):
        add_entry(page, LIBRARIES, QWEN_NAME, fitz)
    assert (page.get_links(), page.read_contents()) == before
    doc.close()
