"""The HTML shell used by ``report.render_html``: styles plus markup.

Kept in its own module so the stylesheet can be read without scrolling past
the Python that fills the placeholders.  Placeholders are ``__NAME__`` tokens
replaced verbatim; nothing in this file is executable.
"""
from __future__ import annotations

HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>token-audit report</title>
<style>
  :root {
    color-scheme: dark;
    --bg: #070b12;
    --panel: #0f1724;
    --panel-2: #131d2e;
    --line: #1e293b;
    --line-soft: #162033;
    --text: #dbe3ee;
    --muted: #8b9bb4;
    --faint: #64748b;
    --accent: #22d3ee;
    --accent-2: #60a5fa;
    --good: #4ade80;
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    margin: 0; color: var(--text);
    background: radial-gradient(1100px 500px at 8% -12%, #12263c 0%, rgba(7, 11, 18, 0) 60%), var(--bg);
    font: 15px/1.6 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  .topbar {
    position: sticky; top: 0; z-index: 5; border-bottom: 1px solid var(--line);
    background: rgba(7, 11, 18, 0.86); backdrop-filter: blur(8px);
  }
  .topbar .inner {
    max-width: 1140px; margin: 0 auto; padding: 12px 32px;
    display: flex; align-items: center; gap: 18px; flex-wrap: wrap;
  }
  .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; color: #f3f6fb; }
  .brand i {
    width: 9px; height: 9px; border-radius: 50%; background: var(--accent);
    box-shadow: 0 0 0 4px rgba(34, 211, 238, 0.15);
  }
  nav { display: flex; gap: 4px; margin-left: auto; flex-wrap: wrap; }
  nav a {
    padding: 5px 12px; border-radius: 999px; font-size: 13px; color: var(--muted);
    text-decoration: none;
  }
  nav a:hover { background: var(--panel-2); color: var(--text); }
  .wrap { max-width: 1140px; margin: 0 auto; padding: 34px 32px 72px; }
  h1 { font-size: 28px; margin: 0 0 6px; color: #f5f8fc; letter-spacing: -0.02em; }
  h2 {
    font-size: 13px; text-transform: uppercase; letter-spacing: 0.1em;
    color: var(--muted); margin: 44px 0 14px; font-weight: 650;
  }
  .sub { color: var(--muted); margin: 0; font-size: 13.5px; }
  .mono, code { font-family: ui-monospace, SFMono-Regular, Consolas, "Cascadia Mono", monospace; }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(176px, 1fr)); gap: 14px; margin-top: 24px; }
  .card {
    background: linear-gradient(180deg, var(--panel-2) 0%, var(--panel) 100%);
    border: 1px solid var(--line); border-radius: 12px; padding: 15px 18px 14px;
  }
  .card .k { font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); }
  .card .v { font-size: 25px; font-weight: 680; color: #f5f8fc; font-variant-numeric: tabular-nums; letter-spacing: -0.01em; }
  .card .s { font-size: 11.5px; color: var(--faint); }
  .card.good { border-color: rgba(74, 222, 128, 0.35); }
  .card.good .v { color: var(--good); }
  .panels { display: grid; grid-template-columns: 1fr; gap: 16px; margin-top: 20px; }
  .panel { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px 10px; margin: 0; }
  .panel figcaption { font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); margin-bottom: 6px; }
  .bars { width: 100%; height: auto; display: block; }
  .svg-label { fill: #cbd5e1; font-size: 13.5px; font-family: ui-monospace, Consolas, monospace; }
  .svg-value { fill: #94a3b8; font-size: 12.5px; font-family: ui-monospace, Consolas, monospace; }
  .svg-value.inside { fill: #f8fafc; }
  .donut-wrap { display: flex; align-items: center; gap: 22px; max-width: 660px; }
  .donut { width: 190px; height: 190px; flex: 0 0 170px; }
  .donut-v { fill: #f5f8fc; font-size: 20px; font-weight: 700; text-anchor: middle; font-family: ui-sans-serif, system-ui, sans-serif; }
  .donut-k { fill: #8b9bb4; font-size: 11px; text-anchor: middle; font-family: ui-sans-serif, system-ui, sans-serif; }
  .legend { list-style: none; margin: 0; padding: 0; flex: 1; min-width: 0; }
  .legend li { display: grid; grid-template-columns: 10px 1fr auto 42px; gap: 8px; align-items: center; padding: 4px 0; font-size: 12.5px; }
  .legend .sw { width: 10px; height: 10px; border-radius: 3px; }
  .legend .nm { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: ui-monospace, Consolas, monospace; }
  .legend .val { color: #e2e8f0; font-variant-numeric: tabular-nums; }
  .legend .pct { color: var(--faint); text-align: right; font-variant-numeric: tabular-nums; }
  .fradio { position: absolute; opacity: 0; pointer-events: none; }
  .chips { display: flex; gap: 8px; flex-wrap: wrap; margin: 0 0 14px; }
  .chips label {
    cursor: pointer; padding: 5px 13px; border-radius: 999px; border: 1px solid var(--line);
    background: var(--panel); color: var(--muted); font-size: 13px; user-select: none;
  }
  .chips label:hover { border-color: #2b3b55; color: var(--text); }
  .chips label.zero { opacity: 0.45; }
  .chips label span { color: var(--faint); margin-left: 4px; font-variant-numeric: tabular-nums; }
  #sev-all:checked ~ .chips label[for="sev-all"],
  #sev-high:checked ~ .chips label[for="sev-high"],
  #sev-medium:checked ~ .chips label[for="sev-medium"],
  #sev-low:checked ~ .chips label[for="sev-low"],
  #sev-info:checked ~ .chips label[for="sev-info"] {
    background: rgba(34, 211, 238, 0.13); border-color: rgba(34, 211, 238, 0.55); color: #e6f9fd;
  }
  #sev-high:checked ~ .findings .finding:not(.high) { display: none; }
  #sev-medium:checked ~ .findings .finding:not(.medium) { display: none; }
  #sev-low:checked ~ .findings .finding:not(.low) { display: none; }
  #sev-info:checked ~ .findings .finding:not(.info) { display: none; }
  .finding {
    background: var(--panel); border: 1px solid var(--line); border-left: 3px solid var(--line);
    border-radius: 10px; padding: 12px 16px 12px; margin-bottom: 10px;
  }
  .finding.high { border-left-color: #ff8787; }
  .finding.medium { border-left-color: #fbbf24; }
  .finding.low { border-left-color: #60a5fa; }
  .finding.info { border-left-color: #6b7280; }
  .fmain {
    display: grid; grid-template-columns: 72px 186px 1fr 86px 98px;
    gap: 12px; align-items: baseline;
  }
  .sev {
    display: inline-block; text-align: center; padding: 1px 8px; border-radius: 999px;
    font-size: 10.5px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;
  }
  .sev.high { background: #3f1414; color: #ff8787; }
  .sev.medium { background: #3a2a0c; color: #fde68a; }
  .sev.low { background: #10243a; color: #93c5fd; }
  .sev.info { background: #1f2937; color: #9ca3af; }
  .det { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; color: var(--muted); }
  .ftitle { color: #eef3fa; }
  .fnum { text-align: right; font-variant-numeric: tabular-nums; color: var(--muted); }
  .fnum b { color: #eef3fa; font-weight: 650; }
  .fmoney { text-align: right; font-variant-numeric: tabular-nums; color: var(--good); font-weight: 650; }
  .fmoney em { font-style: normal; color: var(--faint); font-weight: 500; font-size: 11.5px; margin-left: 2px; }
  details { margin-top: 8px; }
  summary { cursor: pointer; color: var(--faint); font-size: 12.5px; }
  summary:hover { color: var(--text); }
  .ev { margin: 8px 0 6px; padding-left: 18px; color: var(--muted); font-size: 13px; }
  .ev li { margin: 2px 0; }
  .ev code { font-size: 12.5px; color: #b6c2d4; word-break: break-all; }
  .fix { margin: 6px 0 0; color: #86efac; font-size: 13px; }
  .fix span {
    display: inline-block; font-size: 10.5px; letter-spacing: 0.08em; text-transform: uppercase;
    color: #4ade80; margin-right: 8px; font-weight: 700;
  }
  table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
  th {
    text-align: left; color: var(--muted); font-weight: 600; padding: 6px 10px;
    border-bottom: 1px solid var(--line); font-size: 11.5px; text-transform: uppercase;
    letter-spacing: 0.07em;
  }
  td { padding: 7px 10px; border-bottom: 1px solid #131c2a; vertical-align: top; }
  tr:hover td { background: rgba(34, 211, 238, 0.03); }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
  .meter { display: block; height: 4px; border-radius: 2px; background: var(--line-soft); margin-top: 5px; }
  .meter > span { display: block; height: 4px; border-radius: 2px; background: linear-gradient(90deg, #22d3ee, #60a5fa); }
  .pv { max-width: 560px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #b6c2d4; }
  .muted { color: var(--faint); font-size: 13px; }
  footer { margin-top: 52px; padding-top: 18px; border-top: 1px solid var(--line); color: var(--faint); font-size: 12px; }
  footer p { margin: 4px 0; }
  @media (max-width: 860px) {
    .fmain { grid-template-columns: 72px 1fr 86px 98px; }
    .fmain .det { display: none; }
  }
  @media print {
    body { background: #ffffff; color: #111827; }
    .topbar { position: static; background: none; }
    .card, .panel, .finding { border-color: #d1d5db; background: #ffffff; }
    .card .v, h1, .ftitle { color: #111827; }
  }
</style>
</head>
<body>
<div class="topbar"><div class="inner">
  <span class="brand"><i></i>token-audit report</span>
  <nav>
    <a href="#overview">Overview</a>
    <a href="#findings">Findings</a>
    <a href="#cost">Cost</a>
    <a href="#strings">Strings</a>
  </nav>
</div></div>
<main class="wrap">
<section id="overview">
<h1>token-audit report</h1>
<p class="sub">root <span class="mono">__ROOT__</span> &middot; model <span class="mono">__MODEL__</span>
&middot; pricing snapshot __SNAPSHOT__ (__CURRENCY__ per 1M tokens) &middot; __PROFILE__</p>
<div class="cards">__CARDS__</div>
<div class="panels">
  <figure class="panel">
    <figcaption>Monthly cost by model</figcaption>
    __BARS__
  </figure>
  <figure class="panel">
    <figcaption>Where the saving comes from</figcaption>
    __DONUT__
  </figure>
</div>
</section>
<section id="findings">
<h2>Waste findings</h2>
__FINDINGS__
</section>
<section id="cost">
<h2>Cost per 1,000 calls</h2>
__COSTS__
</section>
<section id="strings">
<h2>Most expensive strings</h2>
__TOP__
</section>
<footer>
<p>Generated by token-audit &mdash; deterministic, offline, no JavaScript, no remote assets.</p>
<p>Token counts replay a committed BPE merge table; measured error against the golden set is
reported by <span class="mono">token-audit accuracy</span>. Cost figures are estimates from the
committed pricing snapshot, not provider invoices. Findings are priced independently, so
overlapping waste can add up to more than the scanned monthly bill.</p>
</footer>
</main>
</body>
</html>
"""
