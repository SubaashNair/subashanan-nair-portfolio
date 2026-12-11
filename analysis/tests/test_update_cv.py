import re
import shutil
from pathlib import Path

import fitz
import pytest

from tools.update_cv import (
    CERT_ANCHOR, FORECAST_TECH_NEW, FORECAST_TECH_OLD, KAGGLE_CERT, LLM_BULLET, LLM_HEAD, LLM_TECH_NEW, PULSE_BULLET, PULSE_BULLET_CURRENT, PULSE_TECH_NEW,
    QWEN_BULLET, QWEN_LABEL, QWEN_LINES, QWEN_NAME, QWEN_TECH, REPO_DIR, RIGHT_EDGE, SUMMARY_NEW, SUMMARY_OLD, Spacing, bullet_lines, change, choose,
    add_entry, delete_last_line, entry, forecast_text, line_text, llm_text, main, page_spans, span_lines, pulse_text, replace_bullet, spacing, summary_text, text_lines, wrap,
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
        add_entry(doc[0], fitz)
    doc.close()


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


def test_the_tool_makes_the_profile_fixes_to_the_original_cv(tmp_path: Path) -> None:
    source = Path(shutil.copy(ORIGINAL_CV, tmp_path / "cv.pdf"))
    run(source, tmp_path / "once.pdf")
    run(tmp_path / "once.pdf", tmp_path / "twice.pdf")

    before = page_texts(ORIGINAL_CV)
    first, second = after = page_texts(tmp_path / "once.pdf")
    assert "Kaggle Top 100 competitor" in before[0] and KAGGLE_CERT in before[1]  # the fixture is the original
    assert page_texts(tmp_path / "twice.pdf") == after
    assert page_texts(CV) == after  # the committed CV is this tool's output
    for text in after:
        assert "Kaggle" not in text and "Top 100" not in text

    # Page 1: only the summary changes, so Penang Pulse and everything else on it stays as it was.
    old_summary, new_summary = (f"{lines[0]} {lines[1]}" for lines in (SUMMARY_OLD, SUMMARY_NEW))
    assert old_summary in before[0] and first == before[0].replace(old_summary, new_summary) != before[0]

    # Page 2: the entries above stay as they were, the Qwen entry follows them, and the sections below follow it,
    # with the Kaggle certification, the last line, gone.
    above, below = before[1].split(" EDUCATION ")
    kept, kaggle = below.split(f" {KAGGLE_CERT} ")
    assert kept.endswith(f"{CERT_ANCHOR} Dec 2021") and kaggle == "| Top 100 placement in a global machine learning competition"
    qwen = words(f"{QWEN_NAME} | {QWEN_LABEL} {QWEN_TECH} • {QWEN_BULLET[0]}")
    assert second == f"{above} {qwen} EDUCATION {kept}"
    assert all(second.count(text) == 1 for text in (QWEN_NAME, QWEN_LABEL, QWEN_TECH, words(QWEN_BULLET[0])))

    # The sections below move down together, by the Qwen entry's height, and keep their gap below the last entry.
    unmoved = ["Exam Guard, Exam Monitoring App", "Documentation MCP Server"]
    moved = ["EDUCATION", "Asia e-University", "Universiti Tun Abdul Razak", "CERTIFICATIONS", "DataCamp", "Certificate ID", "Coursera", "Google for Education"]
    old, new = baselines(ORIGINAL_CV, unmoved + moved), baselines(tmp_path / "once.pdf", [*unmoved, QWEN_NAME, *moved])
    qwen_heading = new.pop(len(unmoved))
    shifts = [round(b - a, 2) for a, b in zip(old, new, strict=True)]
    assert shifts[: len(unmoved)] == [0] * len(unmoved)
    assert shifts[len(unmoved) :] == [shifts[-1]] * len(moved) and shifts[-1] > 0
    assert round(new[len(unmoved)] - qwen_heading, 2) == round(old[len(unmoved)] - old[len(unmoved) - 1], 2)

    with fitz.open(tmp_path / "once.pdf") as doc, fitz.open(ORIGINAL_CV) as original:
        assert len(doc) == 2
        assert [link["uri"] for link in doc[0].get_links()] == [link["uri"] for link in original[0].get_links()]
        page = doc[1]
        assert all(0 <= s["bbox"][1] and s["bbox"][3] <= page.rect.height - 36 for s in page_spans(page))
    assert sorted(p.name for p in (tmp_path / "png").glob("once-*.png")) == ["once-after-p1.png", "once-after-p2.png", "once-before-p1.png", "once-before-p2.png"]


def test_the_tool_leaves_the_repo_cv_as_it_is(tmp_path: Path) -> None:
    run(Path(shutil.copy(CV, tmp_path / "cv.pdf")), tmp_path / "again.pdf")
    assert page_texts(tmp_path / "again.pdf") == page_texts(CV)
