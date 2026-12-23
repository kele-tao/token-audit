"""Renderers: terminal, Markdown, JSON and a self-contained HTML report.

Every renderer is deterministic: no timestamps, no random ids, no locale
dependent formatting.  The HTML report draws its charts with inline SVG and
carries no JavaScript and no remote assets, so the file works offline and diffs
cleanly in review.
"""
from __future__ import annotations

import html
import json
import re

from .html_template import HTML_TEMPLATE
from .models import Finding, ScanResult, Severity
from .scanner import json_ready

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
RED = "\x1b[31m"
GREEN = "\x1b[32m"
YELLOW = "\x1b[33m"
BLUE = "\x1b[34m"
MAGENTA = "\x1b[35m"
CYAN = "\x1b[36m"
GREY = "\x1b[90m"
SEVERITY_COLOUR = {
    Severity.HIGH: BOLD + RED,
    Severity.MEDIUM: YELLOW,
    Severity.LOW: BLUE,
    Severity.INFO: GREY,
}
SEVERITY_ORDER = (Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO)

# Glyphs are optional: a terminal whose encoding cannot carry them (cp936 in a
# legacy Windows console, for example) falls back to ASCII without crashing.
UNICODE_GLYPHS = {
    "bar_full": "\u2588",
    "bar_empty": "\u2591",
    "dot": "\u00b7",
    "rule": "\u2500",
    "branch": "\u251c",
    "leaf": "\u2514",
    "selected": "\u25c0",
    "title_rule": "\u2501",
}
ASCII_GLYPHS = {
    "bar_full": "#",
    "bar_empty": ".",
    "dot": "-",
    "rule": "-",
    "branch": "|",
    "leaf": "`",
    "selected": "<",
    "title_rule": "=",
}
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
RULE_WIDTH = 86


def money(value: float) -> str:
    """Format a dollar amount with thousands separators and cents."""
    return "$%s" % format(value, ",.2f")


def count(value: int) -> str:
    """Format an integer with thousands separators."""
    return format(value, ",")


def _clip(text: str, limit: int) -> str:
    """Clip one line of evidence so it never wraps in a terminal."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 3] + "..."


def _visible(text: str) -> str:
    """Strip ANSI codes; column widths are measured on what the reader sees."""
    return ANSI_RE.sub("", text)


def _pad(text: str, width: int, align: str = "left") -> str:
    """Pad a cell to width, counting only visible characters."""
    gap = max(0, width - len(_visible(text)))
    if align == "right":
        return " " * gap + text
    return text + " " * gap


def colour(text: str, code: str, enabled: bool) -> str:
    """Wrap text in an ANSI code when colour is enabled."""
    if not enabled:
        return text
    return code + text + RESET


def _bar(value: float, maximum: float, width: int, glyphs: dict, use_colour: bool = True) -> str:
    """A fixed-width block bar for value relative to maximum."""
    if maximum <= 0 or value <= 0:
        return colour(glyphs["bar_empty"] * width, GREY, use_colour)
    filled = max(1, min(width, round(width * value / maximum)))
    return colour(glyphs["bar_full"] * filled, CYAN, use_colour) + colour(
        glyphs["bar_empty"] * (width - filled), GREY, use_colour
    )


def _table(
    headers: list[str],
    rows: list[list[str]],
    aligns: list[str] | None = None,
    indent: str = "  ",
    use_colour: bool = True,
) -> list[str]:
    """Render an aligned text table.  Cells may already contain ANSI colour."""
    aligns = aligns or ["left"] * len(headers)
    widths = [len(_visible(label)) for label in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(_visible(cell)))
    header_cells = [
        _pad(colour(label, BOLD, use_colour), widths[index], aligns[index])
        for index, label in enumerate(headers)
    ]
    rule_cells = [
        _pad(colour("-" * width, GREY, use_colour), width, aligns[index])
        for index, width in enumerate(widths)
    ]
    out = [
        (indent + "  ".join(header_cells)).rstrip(),
        (indent + "  ".join(rule_cells)).rstrip(),
    ]
    for row in rows:
        line = indent + "  ".join(
            _pad(cell, widths[index], aligns[index]) for index, cell in enumerate(row)
        )
        out.append(line.rstrip())
    return out


def _fact(label: str, value: str, use_colour: bool) -> str:
    """One label/value row of the summary block."""
    return "  " + colour("%-9s" % label, GREY, use_colour) + value


def detector_savings(findings: list[Finding]) -> list[tuple[str, int, int, float]]:
    """Aggregate findings per detector: (detector, findings, wasted tokens, usd).

    Sorted by monthly saving so the biggest driver is always the first row.
    """
    totals: dict[str, list[float]] = {}
    for finding in findings:
        bucket = totals.setdefault(finding.detector, [0, 0, 0.0])
        bucket[0] += 1
        bucket[1] += finding.wasted_tokens
        bucket[2] += finding.monthly_saving_usd
    rows = [
        (name, int(values[0]), int(values[1]), round(values[2], 2))
        for name, values in totals.items()
    ]
    rows.sort(key=lambda row: (-row[3], row[0]))
    return rows


def _severity_counts(findings: list[Finding]) -> dict[str, int]:
    """How many findings sit at each severity, including zero counts."""
    counts = {severity.value: 0 for severity in SEVERITY_ORDER}
    for finding in findings:
        counts[finding.severity.value] = counts.get(finding.severity.value, 0) + 1
    return counts


def _chosen_cost(result: ScanResult):
    """The cost row for the model the scan was priced with, if present."""
    model_id = str(result.assumptions.get("model", ""))
    for cost in result.costs:
        if cost.model_id == model_id:
            return cost
    return None


def render_terminal(
    result: ScanResult, top: int = 5, use_colour: bool = True, glyphs: bool = True
) -> str:
    """Render the human-readable scan report."""
    g = UNICODE_GLYPHS if glyphs else ASCII_GLYPHS
    lines: list[str] = []
    add = lines.append
    model_id = str(result.assumptions["model"])

    add(
        colour("token-audit scan", BOLD + CYAN, use_colour)
        + "  "
        + colour(result.root, DIM, use_colour)
    )
    add(
        colour(
            "pricing snapshot %s (%s per 1M tokens) %s model %s"
            % (result.pricing_snapshot, result.pricing_currency, g["dot"], model_id),
            DIM,
            use_colour,
        )
    )
    add(colour(g["rule"] * RULE_WIDTH, GREY, use_colour))

    encodings = ", ".join(
        "%s %s" % (name, count(total))
        for name, total in sorted(result.tokens_by_encoding.items())
    )
    average = result.assumptions["avg_input_tokens_per_file"]
    add(
        _fact(
            "files",
            "%d scanned %s %d skipped %s %s bytes"
            % (
                result.files_scanned,
                g["dot"],
                result.files_skipped,
                g["dot"],
                count(result.bytes_scanned),
            ),
            use_colour,
        )
    )
    add(
        _fact(
            "tokens",
            "%s %s %s per file on average"
            % (encodings, g["dot"], count(int(average))),
            use_colour,
        )
    )

    # Cost table: the cheapest models next to the model the scan was priced
    # with, so the trade-off is visible without running --model again.
    add("")
    add(
        colour("COST AT YOUR TRAFFIC", BOLD, use_colour)
        + "  "
        + colour(str(result.assumptions["profile"]), DIM, use_colour)
    )
    chosen = _chosen_cost(result)
    ranked = sorted(result.costs, key=lambda cost: cost.monthly_usd)
    shown = list(ranked[:6])
    if chosen is not None and all(cost.model_id != chosen.model_id for cost in shown):
        shown.append(chosen)
    peak = max((cost.monthly_usd for cost in shown), default=0.0)
    rows: list[list[str]] = []
    for cost in shown:
        label = cost.model_id
        if chosen is not None and cost.model_id == chosen.model_id:
            label += " " + colour(g["selected"] + " selected", CYAN, use_colour)
        rows.append(
            [
                label,
                money(cost.input_usd_per_1k_calls + cost.output_usd_per_1k_calls),
                money(cost.monthly_usd),
                _bar(cost.monthly_usd, peak, 14, g, use_colour),
            ]
        )
    lines.extend(
        _table(
            ["model", "per 1k calls", "monthly", "relative"],
            rows,
            ["left", "right", "right", "left"],
            use_colour=use_colour,
        )
    )

    # Where the money is: one row per detector, then the individual findings.
    grouped = detector_savings(result.findings)
    if grouped:
        add("")
        add(
            colour("WASTE BY DETECTOR", BOLD, use_colour)
            + "  "
            + colour(
                "%s tokens %s %s/month recoverable"
                % (
                    count(sum(row[2] for row in grouped)),
                    g["dot"],
                    money(result.monthly_saving_usd),
                ),
                DIM,
                use_colour,
            )
        )
        total_usd = result.monthly_saving_usd or 0.0
        rows = []
        for name, found, tokens, usd in grouped:
            share = (100.0 * usd / total_usd) if total_usd else 0.0
            rows.append(
                [
                    name,
                    str(found),
                    count(tokens),
                    money(usd),
                    _bar(usd, total_usd, 16, g, use_colour)
                    + " "
                    + colour("%4.1f%%" % share, DIM, use_colour),
                ]
            )
        lines.extend(
            _table(
                ["detector", "n", "tokens", "usd/month", "share"],
                rows,
                ["left", "right", "right", "right", "left"],
                use_colour=use_colour,
            )
        )

    add("")
    header = "WASTE FINDINGS (%d)  estimated %s/month recoverable" % (
        len(result.findings),
        money(result.monthly_saving_usd),
    )
    add(colour(header, BOLD + YELLOW, use_colour))
    if not result.findings:
        add("  no waste detected")
    for finding in result.findings:
        badge = colour(
            "%-6s" % finding.severity.value.upper(),
            SEVERITY_COLOUR[finding.severity],
            use_colour,
        )
        add(
            "  %s %s %s %s  %s"
            % (
                badge,
                _pad(finding.detector, 24),
                _pad(count(finding.wasted_tokens) + " tok", 10, "right"),
                _pad(money(finding.monthly_saving_usd) + "/mo", 11, "right"),
                finding.title,
            )
        )
        if finding.evidence:
            add(
                "         %s %s"
                % (
                    colour(g["branch"], GREY, use_colour),
                    colour(_clip(finding.evidence[0], 104), DIM, use_colour),
                )
            )
        add(
            "         %s %s"
            % (
                colour(g["leaf"], GREY, use_colour),
                colour("fix: " + _clip(finding.recommendation, 100), GREEN, use_colour),
            )
        )
    add("")

    add(colour("TOP %d STRINGS" % top, BOLD, use_colour))
    rows = []
    for tokens, segment, occurrences in result.top_segments[:top]:
        preview = " ".join(segment.text.split())
        if len(preview) > 52:
            preview = preview[:49] + "..."
        suffix = (
            " " + colour("x%d" % occurrences, YELLOW, use_colour) if occurrences > 1 else ""
        )
        rows.append(
            [
                count(tokens),
                "%s:%d" % (segment.source or "inline", segment.line),
                colour(preview, DIM, use_colour) + suffix,
            ]
        )
    lines.extend(
        _table(["tokens", "location", "preview"], rows, ["right", "left", "left"], use_colour=use_colour)
    )
    add("")

    add(
        colour(
            "totals: %s tokens %s %d findings %s %s estimated monthly saving"
            % (
                count(result.total_tokens),
                g["dot"],
                len(result.findings),
                g["dot"],
                money(result.monthly_saving_usd),
            ),
            BOLD,
            use_colour,
        )
    )
    add(
        colour(
            "token counts replay a committed BPE merge table; run 'token-audit "
            "accuracy' to see measured error against the golden set.",
            DIM,
            use_colour,
        )
    )
    if result.findings:
        add(
            colour(
                "findings are priced independently, so overlapping waste can add up "
                "to more than the scanned monthly bill.",
                DIM,
                use_colour,
            )
        )
    return "\n".join(lines)


def render_markdown(result: ScanResult) -> str:
    """Render the scan as a Markdown report."""
    lines: list[str] = []
    add = lines.append
    add("# token-audit report")
    add("")
    add("Pricing snapshot %s (%s per 1M tokens). Model: %s." % (
        result.pricing_snapshot, result.pricing_currency, result.assumptions["model"]
    ))
    add("")
    add("| metric | value |")
    add("| --- | --- |")
    add("| files scanned | %d |" % result.files_scanned)
    add("| bytes scanned | %s |" % count(result.bytes_scanned))
    for name, total in sorted(result.tokens_by_encoding.items()):
        add("| tokens (%s) | %s |" % (name, count(total)))
    add("| findings | %d |" % len(result.findings))
    add("| estimated monthly saving | %s |" % money(result.monthly_saving_usd))
    add("")
    add("## Findings")
    add("")
    add("| severity | detector | wasted tokens | monthly saving | recommendation |")
    add("| --- | --- | --- | --- | --- |")
    for finding in result.findings:
        add(
            "| %s | %s | %s | %s | %s |"
            % (
                finding.severity.value,
                finding.detector,
                count(finding.wasted_tokens),
                money(finding.monthly_saving_usd),
                finding.recommendation.replace("|", "/"),
            )
        )
    add("")
    add("## Cost per 1,000 calls")
    add("")
    add("| model | provider | input | output | monthly |")
    add("| --- | --- | --- | --- | --- |")
    for cost in sorted(result.costs, key=lambda item: item.monthly_usd):
        add(
            "| %s | %s | %s | %s | %s |"
            % (
                cost.model_id,
                cost.provider,
                money(cost.input_usd_per_1k_calls),
                money(cost.output_usd_per_1k_calls),
                money(cost.monthly_usd),
            )
        )
    add("")
    add("## Top strings")
    add("")
    add("| tokens | location | preview | repeats |")
    add("| --- | --- | --- | --- |")
    for tokens, segment, occurrences in result.top_segments:
        preview = " ".join(segment.text.split())[:70].replace("|", "/")
        add(
            "| %s | %s:%d | %s | %d |"
            % (count(tokens), segment.source, segment.line, preview, occurrences)
        )
    add("")
    return "\n".join(lines)


def _bar_width(value: float, maximum: float, width: int = 620) -> float:
    """Scale a value to a bar width, keeping a minimum visible bar."""
    if maximum <= 0:
        return 0.0
    return max(2.0, width * value / maximum)


def _svg_bar_chart(title: str, rows: list[tuple[str, float]], unit: str) -> str:
    """Build a horizontal bar chart as inline SVG."""
    if not rows:
        return ""
    maximum = max(value for _label, value in rows)
    row_height = 29
    top = 4
    height = top + row_height * len(rows) + 12
    bar_x = 238
    track = 620
    parts = [
        '<svg class="bars" role="img" aria-label="%s" viewBox="0 0 1000 %d" '
        'xmlns="http://www.w3.org/2000/svg">' % (html.escape(title), height),
        '<defs><linearGradient id="bar" x1="0" x2="1">'
        '<stop offset="0%" stop-color="#22d3ee"/>'
        '<stop offset="100%" stop-color="#60a5fa"/>'
        "</linearGradient></defs>",
    ]
    for index, (label, value) in enumerate(rows):
        y = top + index * row_height
        width = _bar_width(value, maximum, track)
        shown = label if len(label) <= 22 else label[:20] + "..."
        parts.append(
            '<text x="%d" y="%d" class="svg-label" text-anchor="end">%s</text>'
            % (bar_x - 12, y + 12, html.escape(shown))
        )
        parts.append(
            '<rect x="%d" y="%d" width="%d" height="16" rx="4" fill="#162033"/>'
            % (bar_x, y, track)
        )
        parts.append(
            '<rect x="%d" y="%d" width="%.1f" height="16" rx="4" fill="url(#bar)"/>'
            % (bar_x, y, width)
        )
        text = "%s%s" % (unit, format(value, ",.2f"))
        text_x = bar_x + width + 8
        if text_x + 7 * len(text) > 992:
            text_x = bar_x + width - 8
            parts.append(
                '<text x="%.1f" y="%d" class="svg-value inside" text-anchor="end">%s</text>'
                % (text_x, y + 12, html.escape(text))
            )
        else:
            parts.append(
                '<text x="%.1f" y="%d" class="svg-value">%s</text>'
                % (text_x, y + 12, html.escape(text))
            )
    parts.append("</svg>")
    return "".join(parts)


DONUT_COLOURS = (
    "#22d3ee", "#60a5fa", "#a78bfa", "#34d399", "#fbbf24", "#f472b6", "#94a3b8",
)


def _savings_rows(findings: list[Finding], limit: int = 5) -> list[tuple[str, int, int, float]]:
    """Savings by detector, folded into a top-N list plus an 'other' bucket."""
    rows = detector_savings(findings)
    if len(rows) <= limit:
        return rows
    head = rows[:limit]
    rest = rows[limit:]
    head.append(
        (
            "other detectors",
            sum(row[1] for row in rest),
            sum(row[2] for row in rest),
            round(sum(row[3] for row in rest), 2),
        )
    )
    return head


def _donut_block(findings: list[Finding]) -> str:
    """Donut of the monthly saving per detector, with a legend."""
    rows = _savings_rows(findings)
    total = sum(row[3] for row in rows)
    if total <= 0:
        return '<p class="muted">No estimated saving to chart.</p>'
    radius = 70.0
    circumference = 2.0 * 3.141592653589793 * radius
    parts = [
        '<svg class="donut" role="img" aria-label="monthly saving by detector" '
        'viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">',
        '<circle cx="100" cy="100" r="%.0f" fill="none" stroke="#162033" stroke-width="22"/>'
        % radius,
    ]
    offset = 0.0
    for index, row in enumerate(rows):
        usd = row[3]
        length = circumference * usd / total
        colour_hex = DONUT_COLOURS[min(index, len(DONUT_COLOURS) - 1)]
        parts.append(
            '<circle cx="100" cy="100" r="%.0f" fill="none" stroke="%s" stroke-width="22" '
            'stroke-dasharray="%.2f %.2f" stroke-dashoffset="%.2f" '
            'transform="rotate(-90 100 100)"/>'
            % (radius, colour_hex, max(length - 2.0, 0.6), circumference, -offset)
        )
        offset += length
    parts.append('<text x="100" y="97" class="donut-v">%s</text>' % html.escape(money(total)))
    parts.append('<text x="100" y="117" class="donut-k">per month</text>')
    parts.append("</svg>")
    legend = "".join(
        '<li><span class="sw" style="background:%s"></span>'
        '<span class="nm">%s</span><span class="val">%s</span>'
        '<span class="pct">%d%%</span></li>'
        % (
            DONUT_COLOURS[min(index, len(DONUT_COLOURS) - 1)],
            html.escape(row[0]),
            money(row[3]),
            round(100.0 * row[3] / total),
        )
        for index, row in enumerate(rows)
    )
    return '<div class="donut-wrap">%s<ul class="legend">%s</ul></div>' % (
        "".join(parts),
        legend,
    )


def _finding_card(finding: Finding, index: int) -> str:
    """One finding as a card with collapsible evidence and fix."""
    evidence = "".join(
        "<li><code>%s</code></li>" % html.escape(item) for item in finding.evidence
    ) or "<li><code>no evidence string</code></li>"
    opened = " open" if index == 0 else ""
    return (
        '<article class="finding %s">'
        '<div class="fmain">'
        '<span class="sev %s">%s</span>'
        '<span class="det">%s</span>'
        '<span class="ftitle">%s</span>'
        '<span class="fnum"><b>%s</b> tok</span>'
        '<span class="fmoney">%s<em>/mo</em></span>'
        "</div>"
        '<details%s><summary>evidence &amp; fix</summary>'
        '<ul class="ev">%s</ul>'
        '<p class="fix"><span>fix</span>%s</p>'
        "</details></article>"
        % (
            finding.severity.value,
            finding.severity.value,
            html.escape(finding.severity.value),
            html.escape(finding.detector),
            html.escape(finding.title),
            count(finding.wasted_tokens),
            money(finding.monthly_saving_usd),
            opened,
            evidence,
            html.escape(finding.recommendation),
        )
    )


def render_html(result: ScanResult) -> str:
    """Render a deterministic, offline HTML report with inline SVG charts."""
    counts = _severity_counts(result.findings)
    chosen = _chosen_cost(result)
    cards: list[tuple[str, str, str, str]] = [
        (
            "files scanned",
            str(result.files_scanned),
            "%s bytes" % count(result.bytes_scanned),
            "",
        )
    ]
    for name, total in sorted(result.tokens_by_encoding.items()):
        cards.append(
            (
                "tokens (%s)" % name,
                count(total),
                "%s per file on average"
                % count(int(result.assumptions["avg_input_tokens_per_file"])),
                "",
            )
        )
    cards.append(
        (
            "findings",
            str(len(result.findings)),
            " &middot; ".join(
                "%d %s" % (counts[severity.value], severity.value)
                for severity in SEVERITY_ORDER
                if counts[severity.value]
            )
            or "none detected",
            "",
        )
    )
    if chosen is not None:
        cards.append(
            (
                "cost on %s" % chosen.model_id,
                money(chosen.monthly_usd),
                "at your traffic profile",
                "",
            )
        )
    cards.append(
        ("est. monthly saving", money(result.monthly_saving_usd), "sum of findings", " good")
    )
    card_html = "".join(
        '<div class="card%s"><div class="k">%s</div><div class="v">%s</div>'
        '<div class="s">%s</div></div>' % (cls, html.escape(key), html.escape(value), sub)
        for key, value, sub, cls in cards
    )

    bars = _svg_bar_chart(
        "monthly USD by model",
        [
            (cost.model_id, cost.monthly_usd)
            for cost in sorted(result.costs, key=lambda item: -item.monthly_usd)[:8]
        ],
        "$",
    )
    donut = _donut_block(result.findings)

    if result.findings:
        radios = ['<input class="fradio" type="radio" name="sev" id="sev-all" checked>']
        chips = ['<label for="sev-all">all <span>%d</span></label>' % len(result.findings)]
        for severity in SEVERITY_ORDER:
            name = severity.value
            radios.append(
                '<input class="fradio" type="radio" name="sev" id="sev-%s">' % name
            )
            chips.append(
                '<label for="sev-%s"%s>%s <span>%d</span></label>'
                % (name, "" if counts[name] else ' class="zero"', name, counts[name])
            )
        findings_html = (
            "".join(radios)
            + '<div class="chips">'
            + "".join(chips)
            + "</div>"
            + '<div class="findings">'
            + "".join(
                _finding_card(finding, index)
                for index, finding in enumerate(result.findings)
            )
            + "</div>"
        )
    else:
        findings_html = '<p class="muted">No waste detected in this input.</p>'

    peak = max((cost.monthly_usd for cost in result.costs), default=0.0)
    cost_rows = "".join(
        '<tr><td class="mono">%s</td><td>%s</td><td class="num">%s</td>'
        '<td class="num">%s</td><td class="num">%s'
        '<span class="meter"><span style="width:%.1f%%"></span></span></td></tr>'
        % (
            html.escape(cost.model_id),
            html.escape(cost.provider),
            money(cost.input_usd_per_1k_calls),
            money(cost.output_usd_per_1k_calls),
            money(cost.monthly_usd),
            100.0 * cost.monthly_usd / peak if peak else 0.0,
        )
        for cost in sorted(result.costs, key=lambda item: item.monthly_usd)
    )
    costs_html = (
        "<table><thead><tr><th>model</th><th>provider</th><th class=\"num\">input / 1k calls</th>"
        "<th class=\"num\">output / 1k calls</th><th class=\"num\">monthly</th></tr></thead>"
        "<tbody>%s</tbody></table>" % cost_rows
    )

    top_rows = "".join(
        '<tr><td class="num">%s</td><td class="mono">%s:%d</td>'
        '<td><div class="pv">%s</div></td>'
        '<td class="num">%d</td></tr>'
        % (
            count(tokens),
            html.escape(segment.source or "inline"),
            segment.line,
            html.escape(" ".join(segment.text.split())[:110]),
            occurrences,
        )
        for tokens, segment, occurrences in result.top_segments
    )
    top_html = (
        "<table><thead><tr><th class=\"num\">tokens</th><th>location</th><th>preview</th>"
        "<th class=\"num\">repeats</th></tr></thead><tbody>%s</tbody></table>" % top_rows
    )

    page = HTML_TEMPLATE
    replacements = {
        "__ROOT__": html.escape(result.root),
        "__MODEL__": html.escape(str(result.assumptions["model"])),
        "__SNAPSHOT__": html.escape(result.pricing_snapshot),
        "__CURRENCY__": html.escape(result.pricing_currency),
        "__PROFILE__": html.escape(str(result.assumptions["profile"])),
        "__CARDS__": card_html,
        "__BARS__": bars,
        "__DONUT__": donut,
        "__FINDINGS__": findings_html,
        "__COSTS__": costs_html,
        "__TOP__": top_html,
    }
    for key, value in replacements.items():
        page = page.replace(key, value)
    return page


def render_json(result: ScanResult) -> str:
    """Render the scan as stable, indented JSON."""
    payload = json_ready(result)
    payload["findings"] = [json_ready(finding) for finding in result.findings]
    payload["top_segments"] = [
        {
            "tokens": tokens,
            "occurrences": occurrences,
            "segment": json_ready(segment),
        }
        for tokens, segment, occurrences in result.top_segments
    ]
    payload["costs"] = [json_ready(cost) for cost in result.costs]
    payload["documents"] = [json_ready(document) for document in result.documents]
    payload["monthly_saving_usd"] = result.monthly_saving_usd
    payload["total_tokens"] = result.total_tokens
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def finding_lines(findings: list[Finding]) -> list[str]:
    """One-line summaries used by the optimize command."""
    return [
        "%s %s (%d tokens)" % (item.severity.value, item.title, item.wasted_tokens)
        for item in findings
    ]
