"""Renderer tests: terminal layout, HTML structure and the no-JavaScript contract."""
from __future__ import annotations

import dataclasses
import pathlib

import pytest

from token_audit.models import Finding, Severity
from token_audit.report import (
    detector_savings,
    render_html,
    render_markdown,
    render_terminal,
)
from token_audit.scanner import scan

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROMPTS = ROOT / "examples" / "prompts"


@pytest.fixture(scope="module")
def result():
    """One scan of the bundled example prompts, shared by every renderer test."""
    return scan(str(PROMPTS))


# --- terminal renderer -----------------------------------------------------


def test_terminal_has_grouped_detector_table(result):
    text = render_terminal(result, top=4, use_colour=False)
    assert "WASTE BY DETECTOR" in text
    assert "near-duplicate-fragment" in text
    assert "WASTE FINDINGS (9)" in text
    assert "totals: 4,152 tokens" in text


def test_terminal_marks_the_priced_model(result):
    text = render_terminal(result, use_colour=False)
    assert "gpt-4o \u25c0 selected" in text
    assert "gpt-4o < selected" in render_terminal(result, use_colour=False, glyphs=False)
    assert "COST AT YOUR TRAFFIC" in text


def test_terminal_without_colour_has_no_escape_codes(result):
    text = render_terminal(result, use_colour=False)
    assert "\x1b[" not in text


def test_terminal_with_colour_has_escape_codes(result):
    text = render_terminal(result, use_colour=True)
    assert "\x1b[" in text
    assert "\x1b[0m" in text


def test_terminal_ascii_fallback_is_pure_ascii(result):
    text = render_terminal(result, use_colour=False, glyphs=False)
    for glyph in ("\u2588", "\u2591", "\u2500", "\u251c", "\u2514", "\u25c0", "\u00b7"):
        assert glyph not in text
    assert "| " in text
    assert "#" in text


def test_terminal_unicode_glyphs_draw_bars(result):
    text = render_terminal(result, use_colour=False, glyphs=True)
    assert "\u2588" in text
    assert "\u2500" in text


def test_terminal_top_table_columns_line_up(result):
    lines = render_terminal(result, top=4, use_colour=False).splitlines()
    start = lines.index("TOP 4 STRINGS")
    table = lines[start + 1 : start + 7]
    assert len(table) == 6
    assert all(line.rstrip() == line for line in table)
    locations = ("rag_answer.md:61", "code_review.md:9", "sql_analyst.md:8", "onboarding.md:8")
    offsets = {line.index(location) for line, location in zip(table[2:], locations, strict=True)}
    assert len(offsets) == 1


def test_terminal_reports_a_clean_directory(tmp_path):
    (tmp_path / "clean.md").write_text("One short sentence with nothing to fix.", encoding="utf-8")
    text = render_terminal(scan(str(tmp_path)), use_colour=False)
    assert "no waste detected" in text
    assert "WASTE BY DETECTOR" not in text


def test_terminal_findings_carry_evidence_and_fix(result):
    text = render_terminal(result, top=1, use_colour=False)
    assert "base64-blob" in text
    assert "fix: " in text
    assert "rag_answer.md: 1366 base64 chars" in text


# --- detector aggregation --------------------------------------------------


def test_detector_savings_groups_and_sorts(result):
    rows = detector_savings(result.findings)
    assert sum(row[1] for row in rows) == len(result.findings)
    assert sum(row[2] for row in rows) == sum(f.wasted_tokens for f in result.findings)
    savings = [row[3] for row in rows]
    assert savings == sorted(savings, reverse=True)
    assert rows[0][0] in {finding.detector for finding in result.findings}


def test_detector_savings_of_nothing_is_empty():
    assert detector_savings([]) == []


# --- HTML report -----------------------------------------------------------


def test_html_carries_no_script_and_no_remote_assets(result):
    page = render_html(result)
    assert "<script" not in page
    assert " src=" not in page
    assert "href=\"http" not in page


def test_html_has_severity_filter_controls(result):
    page = render_html(result)
    assert 'id="sev-high"' in page
    assert 'for="sev-high"' in page
    assert 'id="sev-all" checked' in page


def test_html_findings_are_collapsible_details(result):
    page = render_html(result)
    assert page.count("<details") == len(result.findings)
    assert page.count("<details open>") == 1
    assert "evidence &amp; fix" in page


def test_html_draws_bars_and_donut(result):
    page = render_html(result)
    assert 'class="bars"' in page
    assert 'class="donut"' in page
    assert "linearGradient" in page
    assert "Where the saving comes from" in page


def test_html_kpi_cards_include_cost_and_saving(result):
    page = render_html(result)
    assert "est. monthly saving" in page
    assert "cost on gpt-4o" in page
    assert "$167.48" in page
    assert "$124.50" in page


def test_html_escapes_finding_text(result):
    injected = Finding(
        detector="demo",
        title="<b>bold</b> & <script>x</script>",
        severity=Severity.HIGH,
        wasted_tokens=3,
        monthly_saving_usd=0.5,
        evidence=("<img src=x onerror=1>",),
        recommendation="keep <it> safe",
    )
    page = render_html(dataclasses.replace(result, findings=[injected]))
    assert "<script>x" not in page
    assert "&lt;b&gt;bold&lt;/b&gt;" in page
    assert "&lt;img src=x" in page
    assert "keep &lt;it&gt; safe" in page


def test_html_without_findings_still_renders(tmp_path):
    (tmp_path / "clean.md").write_text("One short sentence with nothing to fix.", encoding="utf-8")
    page = render_html(scan(str(tmp_path)))
    assert "No waste detected in this input." in page
    assert "No estimated saving to chart." in page
    assert 'id="sev-high"' not in page


def test_html_is_byte_identical_across_runs(result):
    assert render_html(result) == render_html(scan(str(PROMPTS)))


# --- markdown --------------------------------------------------------------


def test_markdown_lists_filtered_findings(tmp_path):
    (tmp_path / "a.md").write_text("inline data " + "A" * 700, encoding="utf-8")
    report = render_markdown(scan(str(tmp_path)))
    assert "| severity | detector |" in report
    assert "base64-blob" in report
