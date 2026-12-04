"""The report's inline stylesheet and script. No external assets: the page works offline.

Design tokens come first (colour, type, space); colour carries meaning only through the
status tokens (ok, warn, bad) and the one accent used for interactive elements.

The script builds every piece of call data into the page with `textContent`, never
`innerHTML`, so a transcript cannot inject markup or script into the report.
"""

CSS = """
:root {
  --bg: #0f1012; --bg-raised: #151619; --bg-hover: #1a1b1f; --bg-active: #202127;
  --bg-elevated: #1c1d22;
  --line: #24262b; --line-strong: #31343a;
  --text: #e6e7ea; --text-2: #a3a6ad; --text-3: #6f737b;
  --accent: #7b83f2; --accent-text: #a5abff; --accent-soft: rgba(123, 131, 242, 0.14);
  --ok: #4fae7e; --warn: #d6a23e; --bad: #e1585c;
  --ok-soft: rgba(79, 174, 126, 0.12); --warn-soft: rgba(214, 162, 62, 0.14);
  --bad-soft: rgba(225, 88, 92, 0.12);
  --mark-v: rgba(225, 88, 92, 0.24); --mark-u: rgba(214, 162, 62, 0.24);
  --font: "Inter", "Inter var", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui,
    sans-serif;
  --mono: "JetBrains Mono", ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace;
  --radius: 6px; --radius-lg: 8px;
  --ease: 120ms ease;
  color-scheme: dark;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--bg); color: var(--text); font: 13.5px/1.55 var(--font);
  font-feature-settings: "cv11", "ss01"; -webkit-font-smoothing: antialiased; }
a { color: inherit; }
h1, h2, h3, h4, p { margin: 0; }
h1 { font-size: 20px; font-weight: 600; letter-spacing: -0.01em; }
h2 { font-size: 15px; font-weight: 600; letter-spacing: -0.005em; }
h3 { font-size: 13.5px; font-weight: 600; }
.mono, code, kbd { font-family: var(--mono); font-size: 0.9em; }
code { color: var(--text-2); word-break: break-all; }
kbd { border: 1px solid var(--line-strong); border-bottom-width: 2px; border-radius: 4px;
  padding: 0 4px; color: var(--text-2); }
.muted { color: var(--text-3); }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0);
  white-space: nowrap; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 4px; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.ok-text { color: var(--ok); } .bad-text { color: var(--bad); } .warn-text { color: var(--warn); }

/* dots: status, severity and verdict */
.dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; flex: none;
  background: var(--text-3); vertical-align: 1px; }
.dot.ok, .dot.pass { background: var(--ok); }
.dot.warn, .dot.review, .dot.major { background: var(--warn); }
.dot.bad, .dot.fail, .dot.critical { background: var(--bad); }
.dot.minor { background: var(--text-3); }

/* app shell */
.topbar { position: sticky; top: 0; z-index: 20; background: var(--bg);
  border-bottom: 1px solid var(--line); }
.topbar-in { display: flex; align-items: center; gap: 28px; height: 52px; max-width: 1600px;
  margin: 0 auto; padding: 0 24px; }
.brand { display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 14px;
  text-decoration: none; letter-spacing: -0.01em; }
.logo { width: 18px; height: 18px; color: var(--accent-text); }
.nav { display: flex; gap: 2px; overflow-x: auto; scrollbar-width: none; }
.nav a { padding: 6px 10px; border-radius: var(--radius); color: var(--text-2);
  text-decoration: none; white-space: nowrap; transition: background var(--ease), color var(--ease); }
.nav a:hover { background: var(--bg-hover); color: var(--text); }
.nav a[aria-current="page"] { background: var(--bg-active); color: var(--text); }
.context { margin-left: auto; display: flex; align-items: center; gap: 14px; color: var(--text-3);
  font-size: 12.5px; white-space: nowrap; }
.health-pill { display: inline-flex; align-items: center; gap: 7px; padding: 3px 10px;
  border: 1px solid var(--line); border-radius: 999px; color: var(--text-2);
  text-decoration: none; transition: border-color var(--ease); }
.health-pill:hover { border-color: var(--line-strong); color: var(--text); }
main { max-width: 1240px; margin: 0 auto; padding: 28px 32px 56px; }
body[data-page="calls"] main { max-width: 1600px; padding: 20px 24px 24px; }
.foot { max-width: 1240px; margin: 0 auto; padding: 18px 32px 40px; color: var(--text-3);
  font-size: 12px; border-top: 1px solid var(--line); }
.foot p + p { margin-top: 2px; }
.js .page { display: none; }
.js .page.active { display: block; animation: fade 140ms ease; }
.page + .page { margin-top: 64px; }
.js .page + .page { margin-top: 0; }
@keyframes fade { from { opacity: 0; } to { opacity: 1; } }

/* shared building blocks */
.page-head { margin-bottom: 20px; }
.page-head .lede { margin-top: 4px; max-width: 760px; }
.lede { color: var(--text-2); font-size: 13px; }
.sec-head { margin: 40px 0 12px; }
.sec-head .lede { margin-top: 3px; max-width: 760px; }
.sec-foot { margin-top: 10px; font-size: 13px; }
.note { margin-top: 10px; font-size: 12.5px; color: var(--text-2); }
.interpret { margin: 12px 0 0; max-width: 820px; color: var(--text-2); }
.minor-head { margin: 22px 0 8px; font-size: 12px; font-weight: 600; color: var(--text-2);
  text-transform: uppercase; letter-spacing: 0.04em; }
a.go { color: var(--accent-text); text-decoration: none; font-size: 13px; }
a.go::after { content: " →"; }
a.go:hover { text-decoration: underline; text-underline-offset: 3px; }
.tag { display: inline-block; padding: 0 6px; border: 1px solid var(--line-strong);
  border-radius: 4px; font-size: 11px; line-height: 17px; color: var(--text-2);
  white-space: nowrap; }
.tag.changed { color: var(--warn); border-color: rgba(214, 162, 62, 0.4); }
.empty { padding: 28px 20px; border: 1px dashed var(--line-strong); border-radius: var(--radius-lg);
  color: var(--text-2); text-align: center; }
.empty .empty-title { color: var(--text); font-weight: 600; margin-bottom: 4px; }
.empty p { max-width: 460px; margin-left: auto; margin-right: auto; }
.table-wrap { overflow-x: auto; }
table.data { border-collapse: collapse; width: 100%; font-size: 12.5px; }
table.data th { text-align: left; font-weight: 500; color: var(--text-3); padding: 7px 12px 7px 0;
  border-bottom: 1px solid var(--line); white-space: nowrap; }
table.data td { padding: 8px 12px 8px 0; border-bottom: 1px solid var(--line); vertical-align: top; }
table.data th.num, table.data td.num { text-align: right; }
table.data a { color: var(--text); text-decoration: none; }
table.data a:hover { color: var(--accent-text); }
.ci { color: var(--text-3); font-size: 11.5px; white-space: nowrap; }
details.more { margin-top: 12px; }
details.more > summary { display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
  color: var(--text-2); font-size: 12.5px; list-style: none; user-select: none; }
details.more > summary::-webkit-details-marker { display: none; }
details.more > summary:hover { color: var(--text); }
details.more[open] > .more-body { animation: fade 140ms ease; }
.more-body { margin-top: 10px; }
.chev { width: 7px; height: 7px; border-right: 1.5px solid currentColor;
  border-bottom: 1.5px solid currentColor; transform: rotate(-45deg); transition: transform var(--ease);
  flex: none; }
details[open] > summary .chev, [aria-expanded="true"] .chev { transform: rotate(45deg); }
select, input[type="search"] { font: inherit; font-size: 13px; color: var(--text);
  background: var(--bg-raised); border: 1px solid var(--line); border-radius: var(--radius);
  height: 30px; padding: 0 10px; transition: border-color var(--ease); }
select:hover, input[type="search"]:hover { border-color: var(--line-strong); }
select:focus-visible, input:focus-visible { outline: none; border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft); }
.seg { display: inline-flex; border: 1px solid var(--line); border-radius: var(--radius);
  padding: 2px; gap: 2px; background: var(--bg-raised); }
.seg button { font: inherit; font-size: 12.5px; color: var(--text-2); background: none; border: 0;
  border-radius: 4px; padding: 3px 10px; cursor: pointer; transition: background var(--ease); }
.seg button:hover { color: var(--text); }
.seg button[aria-pressed="true"] { background: var(--bg-active); color: var(--text); }
.text-btn { font: inherit; font-size: 12.5px; background: none; border: 0; padding: 0;
  color: var(--accent-text); cursor: pointer; }
.toggle { display: inline-flex; align-items: center; gap: 6px; color: var(--text-2); }
.toggle input { accent-color: var(--accent); }
.tip { position: fixed; z-index: 50; max-width: 340px; padding: 8px 10px; font-size: 12.5px;
  background: var(--bg-elevated); border: 1px solid var(--line-strong); border-radius: var(--radius);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45); pointer-events: none; }
.tip strong { display: block; font-weight: 600; }
.tip span { display: block; color: var(--text-2); margin-top: 2px; }

/* overview */
.selfcheck { display: flex; align-items: center; gap: 12px; padding: 10px 14px;
  border: 1px solid var(--line); border-radius: var(--radius-lg); background: var(--bg-raised); }
.selfcheck p { flex: 1; min-width: 0; }
.selfcheck strong { font-weight: 500; margin-right: 6px; }
.selfcheck.bad { border-color: rgba(225, 88, 92, 0.5); background: var(--bad-soft); }
.selfcheck.bad strong { color: var(--text); font-weight: 600; }
.hero { margin: 32px 0 26px; }
.headline { font-size: 30px; line-height: 1.2; font-weight: 600; letter-spacing: -0.02em; }
.subhead { margin-top: 8px; font-size: 15px; color: var(--text-2); }
.verdict-bar { display: flex; gap: 2px; height: 8px; margin-top: 22px; border-radius: 4px;
  overflow: hidden; }
.verdict-bar span { min-width: 3px; }
.seg-fail { background: var(--bad); } .seg-review { background: var(--warn); }
.seg-pass { background: var(--ok); opacity: 0.75; }
.keys { display: flex; flex-wrap: wrap; gap: 6px 22px; margin-top: 10px; font-size: 12.5px; }
.key { display: inline-flex; align-items: center; gap: 7px; color: var(--text-2);
  text-decoration: none; }
.key:hover { color: var(--text); }
.key-n { color: var(--text); font-variant-numeric: tabular-nums; }
.figures { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 0;
  border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
.figure { padding: 14px 20px; border-left: 1px solid var(--line); }
.figure:first-child { border-left: 0; padding-left: 0; }
.figure dt { font-size: 12px; color: var(--text-3); }
.figure dd { margin: 0; }
.figure-value { font-size: 22px; font-weight: 600; letter-spacing: -0.01em; margin-top: 2px;
  font-variant-numeric: tabular-nums; }
.figure-note { font-size: 12px; color: var(--text-3); margin-top: 2px; }
.columns { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 48px; }
.att-list, .p-list, .examples, .checks, .cr-list, .flow, .plain { list-style: none; margin: 0;
  padding: 0; }
.att-row { display: grid; grid-template-columns: 16px minmax(0, 1fr) 64px 96px 12px; gap: 14px;
  align-items: center; padding: 12px 10px; margin: 0 -10px; border-top: 1px solid var(--line);
  border-radius: var(--radius); text-decoration: none; transition: background var(--ease); }
.att-list li:first-child .att-row { border-top-color: transparent; }
.att-row:hover { background: var(--bg-hover); }
.att-row > .dot { justify-self: start; }
.att-title .tag { margin-right: 6px; vertical-align: 1px; }
.att-main { min-width: 0; }
.att-title { display: block; font-weight: 500; }
.att-sub { display: block; font-size: 12.5px; color: var(--text-3); margin-top: 1px; }
.att-sub .sev { text-transform: capitalize; }
.att-row .spark { grid-column: 3; } .att-figure { grid-column: 4; text-align: right; }
.att-row .arrow { grid-column: 5; }
.fig-n { display: block; font-variant-numeric: tabular-nums; font-weight: 500; }
.fig-l { display: block; font-size: 11.5px; color: var(--text-3); }
.arrow { width: 7px; height: 7px; border-right: 1.5px solid var(--text-3);
  border-top: 1.5px solid var(--text-3); transform: rotate(45deg); transition: border-color var(--ease); }
.att-row:hover .arrow { border-color: var(--text); }
.spark { display: inline-flex; align-items: flex-end; gap: 2px; height: 20px; }
.spark i { width: 6px; background: var(--text-3); border-radius: 1px; opacity: 0.8; }
.spark i.zero { height: 2px; background: var(--line-strong); }
.p-list li { display: grid; grid-template-columns: 84px minmax(0, 1fr) 40px; gap: 10px;
  align-items: center; padding: 5px 0; font-size: 12.5px; }
.p-label { color: var(--text-2); }
.p-n { text-align: right; font-variant-numeric: tabular-nums; color: var(--text-2); }
.mini-bar { display: flex; height: 6px; border-radius: 3px; background: var(--line);
  overflow: hidden; }
.mini-bar i { display: block; height: 100%; }
.versions li { display: block; padding: 0; }
.versions a { display: grid; grid-template-columns: auto 1fr auto; grid-template-areas:
  "label tags n" "sub sub sub"; gap: 0 8px; align-items: center; padding: 8px 10px; margin: 0 -10px;
  border-radius: var(--radius); text-decoration: none; transition: background var(--ease); }
.versions a:hover { background: var(--bg-hover); }
.versions .p-label { grid-area: label; color: var(--text); }
.versions .p-sub { grid-area: sub; font-size: 12px; color: var(--text-3); }
.versions .p-n { grid-area: n; }
.versions .tag { justify-self: start; }
.catch { margin-top: 8px; }
.catch-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
.catch-cell { padding: 14px 20px; border-left: 1px solid var(--line); }
.catch-cell:first-child { border-left: 0; padding-left: 0; }
.catch-label { font-size: 12px; color: var(--text-3); }
.catch-value { font-size: 22px; font-weight: 600; margin-top: 2px; font-variant-numeric: tabular-nums; }
.catch-note { font-size: 12px; color: var(--text-2); margin-top: 2px; }
.catch-desc { font-size: 12px; color: var(--text-3); margin-top: 6px; }

/* rules */
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 14px; }
.toolbar-count { margin-left: auto; font-size: 12.5px; color: var(--text-3); }
.rule-table { border-top: 1px solid var(--line); }
.rt-head, .rt-sum { display: grid; grid-template-columns: minmax(240px, 2.6fr) 100px 120px
  minmax(150px, 1fr) 84px 14px; gap: 16px; align-items: center; }
.rt-head { padding: 8px 12px; font-size: 12px; color: var(--text-3); border-bottom: 1px solid var(--line); }
.rt-sum { width: 100%; padding: 11px 12px; font: inherit; color: inherit; text-align: left;
  background: none; border: 0; border-bottom: 1px solid var(--line); cursor: pointer;
  transition: background var(--ease); }
.rt-sum:hover, .rt-row.open .rt-sum { background: var(--bg-hover); }
.rt-title { display: block; font-weight: 500; }
.rt-meta { display: block; font-size: 12px; color: var(--text-3); margin-top: 1px; }
.rt-sev { display: inline-flex; align-items: center; gap: 7px; text-transform: capitalize;
  color: var(--text-2); }
.cell-n { display: block; font-variant-numeric: tabular-nums; }
.cell-sub { display: block; font-size: 11.5px; color: var(--text-3); }
.meter { display: inline-block; width: 72px; height: 4px; border-radius: 2px; background: var(--line);
  overflow: hidden; vertical-align: middle; }
.meter i { display: block; height: 100%; }
.meter.ok i { background: var(--ok); } .meter.warn i { background: var(--warn); }
.meter.bad i { background: var(--bad); }
.meter-n { margin-left: 8px; font-variant-numeric: tabular-nums; }
.na { color: var(--text-3); }
.rt-detail { padding: 18px 12px 26px 12px; border-bottom: 1px solid var(--line);
  background: var(--bg-raised); animation: fade 140ms ease; }
.facts { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 8px 20px; margin: 0;
  max-width: 980px; }
.facts > div { display: contents; }
.facts dt { color: var(--text-3); font-size: 12.5px; }
.facts dd { margin: 0; }
.examples { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 10px; }
.example { display: block; height: 100%; padding: 10px 12px; border: 1px solid var(--line);
  border-radius: var(--radius); text-decoration: none; transition: border-color var(--ease); }
.example:hover { border-color: var(--line-strong); background: var(--bg-hover); }
.ex-head { display: block; font-size: 12px; color: var(--text-3); }
.ex-msg { display: block; margin-top: 3px; }
blockquote { margin: 8px 0 0; padding-left: 10px; border-left: 2px solid var(--line-strong);
  color: var(--text-2); font-size: 12.5px; }
mark { color: inherit; background: var(--mark-v); border-radius: 2px; padding: 0 1px; }

/* integrity */
.status-block { display: flex; gap: 14px; align-items: flex-start; padding: 16px 18px;
  border: 1px solid var(--line); border-radius: var(--radius-lg); background: var(--bg-raised);
  max-width: 900px; }
.status-block .dot { margin-top: 7px; width: 9px; height: 9px; }
.status-block.bad { border-color: rgba(225, 88, 92, 0.5); background: var(--bad-soft); }
.status-title { font-size: 15px; font-weight: 600; margin-bottom: 2px; }
.checks { border-top: 1px solid var(--line); }
.check { display: flex; gap: 14px; padding: 14px 0; border-bottom: 1px solid var(--line); }
.check > .dot { margin-top: 7px; }
.check-main { flex: 1; min-width: 0; }
.check-title { display: flex; gap: 12px; align-items: baseline; font-weight: 500; }
.check-result { margin-left: auto; font-weight: 500; font-variant-numeric: tabular-nums;
  white-space: nowrap; }
.check-body { margin-top: 3px; color: var(--text-2); max-width: 860px; }
.plain { margin-top: 8px; font-size: 12.5px; color: var(--text-2); }
.plain li { padding: 2px 0; }
.plain .mono { color: var(--text-3); margin-right: 6px; }
.hash { margin-top: 8px; }

/* charts */
.charts { display: grid; grid-template-columns: repeat(auto-fill, minmax(440px, 1fr)); gap: 20px;
  margin-top: 20px; }
.chart-card { margin: 0; padding: 16px; border: 1px solid var(--line); border-radius: var(--radius-lg); }
.fig-title { font-weight: 600; margin-bottom: 8px; }
.chart-card figcaption { margin-top: 8px; font-size: 12.5px; color: var(--text-2); }
.chart-card figcaption strong { color: var(--text); font-weight: 500; }
.legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12px; color: var(--text-2);
  margin-bottom: 6px; }
.swatch { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px;
  vertical-align: -1px; }
.swatch.s1 { background: var(--accent); } .swatch.s2 { background: var(--warn); }
.swatch.ring { border: 2px solid var(--warn); } .swatch.ring1 { border: 2px solid var(--accent); }
.swatch.ref { border-top: 1px dashed var(--text-3); border-radius: 0; height: 0; width: 14px; }
.swatch.bad { border: 2px solid var(--bad); }
svg.chart { width: 100%; height: auto; display: block; }
svg .grid { stroke: var(--line); stroke-width: 0.6; }
svg .axis { stroke: var(--line-strong); stroke-width: 1; }
svg .guide { stroke: var(--bad); stroke-dasharray: 4 3; stroke-width: 1; }
svg text { fill: var(--text-2); font-size: 11px; font-family: var(--font); }
svg text.tick, svg text.note { fill: var(--text-3); }
svg text.label { fill: var(--text-2); }
svg text.strong { fill: var(--text); font-weight: 600; }
svg .line { fill: none; stroke-width: 1.75; }
svg .line.s1 { stroke: var(--accent); } svg .dot.s1 { fill: var(--accent); }
svg .line.s2 { stroke: var(--warn); } svg .dot.s2 { fill: var(--warn); }
svg .line.ref { stroke: var(--text-3); stroke-dasharray: 3 3; stroke-width: 1; }
svg .dot.ref { fill: none; }
svg .mark { fill: none; stroke-width: 2; }
svg .mark.s1 { stroke: var(--accent); } svg .mark.s2 { stroke: var(--warn); }
svg .mark.bad { stroke: var(--bad); }

/* detection */
.cr-list { border-top: 1px solid var(--line); }
.cr-row { display: grid; grid-template-columns: minmax(200px, 1.2fr) 1fr 1fr; gap: 24px;
  align-items: center; padding: 14px 0; border-bottom: 1px solid var(--line); }
.cr-label { font-weight: 500; }
.cr-desc { font-size: 12px; color: var(--text-3); }
.cr-cell { display: grid; grid-template-columns: 1fr auto; gap: 2px 10px; align-items: center; }
.cr-name { grid-column: 1 / -1; font-size: 12px; color: var(--text-3); }
.catch-bar { position: relative; height: 6px; border-radius: 3px; background: var(--line); }
.catch-bar i { position: absolute; inset: 0 auto 0 0; border-radius: 3px; background: var(--accent); }
.catch-bar b { position: absolute; top: -3px; width: 1.5px; height: 12px; background: var(--text); }
.cr-n { font-variant-numeric: tabular-nums; font-weight: 500; }
.cr-sub { grid-column: 1 / -1; font-size: 11.5px; color: var(--text-3); }
.flow { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; margin-top: 4px;
  border: 1px solid var(--line); border-radius: var(--radius-lg); }
.flow li { padding: 14px 16px; border-left: 1px solid var(--line); color: var(--text-2);
  font-size: 12.5px; }
.flow li:first-child { border-left: 0; }
.flow-step { color: var(--text); font-weight: 600; font-size: 13px; margin-bottom: 3px; }

/* calls workspace */
.page-calls .page-head { display: flex; align-items: baseline; gap: 16px; flex-wrap: wrap;
  margin-bottom: 14px; }
.page-calls .page-head .lede { margin: 0; }
.workspace { display: grid; grid-template-columns: 320px minmax(0, 1fr) 360px;
  height: calc(100vh - 150px); min-height: 520px; border: 1px solid var(--line);
  border-radius: var(--radius-lg); overflow: hidden; background: var(--bg); }
.pane { min-height: 0; overflow-y: auto; }
.pane + .pane { border-left: 1px solid var(--line); }
.list-pane { display: flex; flex-direction: column; overflow: hidden; background: var(--bg-raised); }
.list-controls { display: flex; flex-direction: column; gap: 8px; padding: 12px;
  border-bottom: 1px solid var(--line); }
.search input { width: 100%; }
.list-controls .seg { display: flex; }
.list-controls .seg button { flex: 1; }
.selects { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.selects label:first-child { grid-column: 1 / -1; }
.selects select { width: 100%; }
.list-meta { display: flex; justify-content: space-between; font-size: 12px; color: var(--text-3); }
.call-list { flex: 1; overflow-y: auto; outline: none; }
.call-row { display: block; width: 100%; padding: 9px 12px 9px 14px; font: inherit; color: inherit;
  text-align: left; background: none; border: 0; border-bottom: 1px solid var(--line);
  border-left: 2px solid transparent; cursor: pointer; transition: background var(--ease); }
.call-row:hover { background: var(--bg-hover); }
.call-row[aria-selected="true"] { background: var(--bg-active); border-left-color: var(--accent); }
.cr-top { display: flex; align-items: center; gap: 8px; }
.cr-id { font-size: 12.5px; }
.cr-time { margin-left: auto; font-size: 11.5px; color: var(--text-3); white-space: nowrap; }
.cr-line { display: block; margin-top: 2px; padding-left: 15px; font-size: 12px; color: var(--text-3);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.more-btn { display: block; width: 100%; padding: 10px; font: inherit; font-size: 12.5px;
  color: var(--accent-text); background: none; border: 0; cursor: pointer; }
.list-empty { padding: 24px 16px; color: var(--text-2); font-size: 12.5px; text-align: center; }
.transcript-pane { padding: 0 0 24px; }
.transcript-pane > .empty, .context-pane > .empty { margin: 20px; }
.t-head { position: sticky; top: 0; z-index: 2; padding: 14px 24px 12px; background: var(--bg);
  border-bottom: 1px solid var(--line); }
.t-title { display: flex; align-items: center; gap: 10px; }
.t-title h2 { font-family: var(--mono); font-size: 14px; font-weight: 500; }
.pill { display: inline-flex; align-items: center; gap: 6px; padding: 1px 8px; font-size: 12px;
  border: 1px solid var(--line-strong); border-radius: 999px; color: var(--text-2); }
.t-meta { margin-top: 3px; font-size: 12.5px; color: var(--text-3); }
.t-warn { margin-top: 6px; font-size: 12.5px; color: var(--warn); }
.turns { list-style: none; margin: 0; padding: 10px 24px 0; }
.turn { display: grid; grid-template-columns: 88px minmax(0, 1fr); gap: 14px; padding: 9px 12px;
  margin: 0 -12px; border-left: 2px solid transparent; border-radius: 0 var(--radius) var(--radius) 0;
  transition: background 300ms ease; }
.turn.flag-v { border-left-color: var(--bad); background: rgba(225, 88, 92, 0.05); }
.turn.flag-u { border-left-color: var(--warn); background: rgba(214, 162, 62, 0.05); }
.turn.pulse { background: var(--accent-soft); }
.who { display: flex; flex-direction: column; font-size: 12px; padding-top: 1px; }
.who-name { color: var(--text-2); font-weight: 500; }
.turn.customer .who-name { color: var(--text-3); }
.who-time { font-family: var(--mono); font-size: 11px; color: var(--text-3); }
.turn-text { color: var(--text); overflow-wrap: anywhere; }
.turn.customer .turn-text { color: var(--text-2); }
.asr-low { display: inline-block; margin-left: 8px; font-size: 11px; color: var(--warn); }
.turn mark { cursor: pointer; border-bottom: 1px solid var(--bad); }
.turn mark.u { background: var(--mark-u); border-bottom-color: var(--warn); }
.turn mark:hover, .turn mark:focus-visible { filter: brightness(1.25); }
.event { margin: 6px 0 6px 102px; font-family: var(--mono); font-size: 11.5px; color: var(--text-3); }
.context-pane { background: var(--bg-raised); }
.side-head { position: sticky; top: 0; z-index: 2; padding: 14px 16px 10px; background: var(--bg-raised);
  border-bottom: 1px solid var(--line); font-size: 12.5px; color: var(--text-2); }
.finding { padding: 14px 16px; border-bottom: 1px solid var(--line); border-left: 2px solid transparent;
  cursor: pointer; transition: background var(--ease); }
.finding:hover { background: var(--bg-hover); }
.finding.active { background: var(--bg-active); border-left-color: var(--accent); }
.f-title { display: flex; gap: 8px; align-items: baseline; font-size: 13.5px; font-weight: 500; }
.f-title .dot { transform: translateY(-1px); }
.f-meta { margin-top: 2px; font-size: 12px; color: var(--text-3); }
.f-meta .v { color: var(--bad); } .f-meta .u { color: var(--warn); }
.f-body { display: grid; grid-template-columns: 1fr; gap: 8px; margin: 10px 0 0; }
.f-body dt { font-size: 11.5px; color: var(--text-3); }
.f-body dd { margin: 1px 0 0; font-size: 12.5px; color: var(--text-2); }
.f-body q { color: var(--text); quotes: "\\201C" "\\201D"; }
.jump { font: inherit; font-size: 12.5px; color: var(--accent-text); background: none; border: 0;
  padding: 0; cursor: pointer; }

/* responsive */
@media (max-width: 1240px) {
  .workspace { grid-template-columns: 300px minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) auto; }
  .list-pane { grid-row: 1 / span 2; }
  .context-pane { grid-column: 2; max-height: 38vh; border-left: 1px solid var(--line);
    border-top: 1px solid var(--line); }
}
@media (max-width: 960px) {
  .columns { grid-template-columns: 1fr; gap: 8px; }
  .figures { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .figure:nth-child(3) { border-left: 0; padding-left: 0; }
  .figure:nth-child(n + 3) { border-top: 1px solid var(--line); }
  .context .ctx-item { display: none; }
  .rt-head, .rt-sum { grid-template-columns: minmax(0, 1fr) 90px 84px 14px; }
  .rt-head > :nth-child(4), .rt-sum > .rt-cov, .rt-head > :nth-child(2), .rt-sum > .rt-sev { display: none; }
  .cr-row { grid-template-columns: 1fr; gap: 10px; }
  .flow { grid-template-columns: 1fr; }
  .flow li { border-left: 0; border-top: 1px solid var(--line); }
  .flow li:first-child { border-top: 0; }
  .facts { grid-template-columns: 1fr; gap: 2px; }
  .facts dd { margin-bottom: 8px; }
}
@media (max-width: 760px) {
  main, body[data-page="calls"] main { padding: 18px 16px 40px; }
  .topbar-in { gap: 14px; padding: 0 14px; }
  .brand span { display: none; }
  .context { display: none; }
  .headline { font-size: 24px; }
  .att-row { grid-template-columns: 16px minmax(0, 1fr) 72px; }
  .att-row .spark, .att-row .arrow { display: none; }
  .att-figure { grid-column: 3; }
  .workspace { display: block; height: auto; border: 0; }
  .pane + .pane { border-left: 0; }
  .list-pane { border: 1px solid var(--line); border-radius: var(--radius-lg); }
  .call-list { max-height: 44vh; }
  .transcript-pane, .context-pane { margin-top: 14px; border: 1px solid var(--line);
    border-radius: var(--radius-lg); max-height: none; overflow: visible; }
  .turn { grid-template-columns: 1fr; gap: 2px; }
  .who { flex-direction: row; gap: 8px; }
  .event { margin-left: 0; }
  .charts { grid-template-columns: 1fr; }
  .examples { grid-template-columns: 1fr; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
"""

JS = r"""
(function () {
  "use strict";
  document.documentElement.classList.add("js");
  var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  function dot(kind) { return el("span", "dot " + kind); }

  // ---- tooltip -----------------------------------------------------------------------
  var tip = $("#tip");
  function showTip(target, lines) {
    if (!tip || !lines.length) return;
    tip.replaceChildren();
    lines.forEach(function (line, i) { tip.appendChild(el(i % 2 ? "span" : "strong", "", line)); });
    tip.hidden = false;
    var box = target.getBoundingClientRect();
    var top = box.bottom + 8;
    if (top + tip.offsetHeight > window.innerHeight - 8) top = box.top - tip.offsetHeight - 8;
    var left = Math.min(box.left, window.innerWidth - tip.offsetWidth - 12);
    tip.style.top = Math.max(8, top) + "px";
    tip.style.left = Math.max(8, left) + "px";
  }
  function hideTip() { if (tip) tip.hidden = true; }

  // ---- router ------------------------------------------------------------------------
  var PAGES = $$(".page").map(function (p) { return p.dataset.page; });
  var current = null;
  var handlers = {};
  function parse() {
    var raw = location.hash.slice(1);
    var q = raw.indexOf("?");
    var name = (q < 0 ? raw : raw.slice(0, q)) || "overview";
    return { name: name, params: new URLSearchParams(q < 0 ? "" : raw.slice(q + 1)) };
  }
  function route() {
    var target = parse();
    if (PAGES.indexOf(target.name) < 0) return;
    hideTip();
    if (target.name !== current) {
      $$(".page").forEach(function (p) { p.classList.toggle("active", p.dataset.page === target.name); });
      $$("[data-nav]").forEach(function (a) {
        if (a.dataset.nav === target.name) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current");
      });
      document.body.dataset.page = target.name;
      current = target.name;
      window.scrollTo(0, 0);
    }
    if (handlers[target.name]) handlers[target.name](target.params);
  }
  window.addEventListener("hashchange", route);

  // ---- rules -------------------------------------------------------------------------
  (function () {
    var table = $("#rule-table");
    if (!table) return;
    var rows = $$(".rt-row", table);
    var severity = $("#rule-severity"), layer = $("#rule-layer"), active = $("#rule-active");
    var count = $("#rule-count"), empty = $("#rules-empty"), seg = $("#rule-split");
    function toggle(row, open) {
      var button = $(".rt-sum", row);
      var next = open === undefined ? button.getAttribute("aria-expanded") !== "true" : open;
      button.setAttribute("aria-expanded", String(next));
      $(".rt-detail", row).hidden = !next;
      row.classList.toggle("open", next);
    }
    rows.forEach(function (row) {
      $(".rt-sum", row).addEventListener("click", function () { toggle(row); });
    });
    function filter() {
      var shown = 0;
      rows.forEach(function (row) {
        var ok = (!severity.value || row.dataset.severity === severity.value)
          && (!layer.value || row.dataset.layer === layer.value)
          && (!active.checked || row.dataset.active === "1");
        row.hidden = !ok;
        if (ok) shown += 1;
      });
      count.textContent = shown + " of " + rows.length + " rules";
      empty.hidden = shown !== 0;
    }
    [severity, layer, active].forEach(function (c) { c.addEventListener("change", filter); });
    function setSplit(value) {
      $$(".by-split", table).forEach(function (s) { s.hidden = s.dataset.split !== value; });
      if (seg) $$("button", seg).forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.dataset.split === value));
      });
    }
    if (seg) seg.addEventListener("click", function (event) {
      var button = event.target.closest("button");
      if (button) setSplit(button.dataset.split);
    });
    setSplit("all");
    filter();
    handlers.rules = function (params) {
      var id = params.get("rule");
      var row = rows.filter(function (r) { return r.dataset.rule === id; })[0];
      if (!row) return;
      row.hidden = false;
      toggle(row, true);
      row.scrollIntoView({ block: "start" });
    };
  })();

  // ---- calls -------------------------------------------------------------------------
  (function () {
    var source = $("#calls-data");
    if (!source) return;
    var data = JSON.parse(source.textContent);
    var calls = data.calls, RULES = data.rules;
    var list = $("#call-list"), detail = $("#call-detail"), side = $("#call-findings");
    var count = $("#call-count"), clear = $("#f-clear"), search = $("#f-search");
    var seg = $("#f-verdict"), ruleSel = $("#f-rule"), sevSel = $("#f-severity");
    var verSel = $("#f-version");
    var PAGE = 300;
    var VERDICT = { FAIL: ["fail", "Failed"], ESCALATE: ["review", "Needs review"],
                    PASS: ["pass", "Passed"] };
    var TIER = { exact: "exact rule", T1: "cue words", T2: "classifier", T3: "review band",
                 ingest: "input check" };
    var RANK = { critical: 0, major: 1, minor: 2 };
    var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var state = { verdict: "", rule: "", severity: "", version: "", q: "" };
    var shown = [], limit = PAGE, selected = null, selectedTurn = null;

    function title(rule) { return (RULES[rule] && RULES[rule].t) || rule; }
    function when(iso) {
      if (!iso) return "";
      return Number(iso.slice(8, 10)) + " " + MONTHS[Number(iso.slice(5, 7)) - 1] + " " + iso.slice(11, 16);
    }
    function clock(seconds) {
      if (seconds === null || seconds === undefined) return "";
      var s = Math.floor(seconds);
      return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
    }
    function textOf(c) {
      if (c._text === undefined) {
        c._text = (c.id + " " + c.turns.map(function (t) {
          return t.seg.map(function (p) { return p[0]; }).join("");
        }).join(" ")).toLowerCase();
      }
      return c._text;
    }

    // filter options from the data itself
    Object.keys(RULES).sort().forEach(function (id) {
      if (!calls.some(function (c) { return c.f.some(function (f) { return f.r === id; }); })) return;
      var option = el("option", "", id + " · " + title(id));
      option.value = id;
      ruleSel.appendChild(option);
    });
    Array.from(new Set(calls.map(function (c) { return c.av; }))).sort().forEach(function (v) {
      var option = el("option", "", "Agent " + v);
      option.value = v;
      verSel.appendChild(option);
    });

    function matches(c) {
      if (state.verdict && c.v !== state.verdict) return false;
      if (state.rule && !c.f.some(function (f) { return f.r === state.rule; })) return false;
      if (state.severity && !c.f.some(function (f) { return f.s === state.severity; })) return false;
      if (state.version && c.av !== state.version) return false;
      var q = state.q.trim().toLowerCase();
      return !q || textOf(c).indexOf(q) !== -1;
    }
    function summary(c) {
      if (!c.f.length) return "No findings";
      var worst = c.f.slice().sort(function (a, b) {
        return (a.o === "violation" ? 0 : 1) - (b.o === "violation" ? 0 : 1)
          || (RANK[a.s] - RANK[b.s]);
      })[0];
      var others = new Set(c.f.map(function (f) { return f.r; })).size - 1;
      return title(worst.r) + (others > 0 ? "  +" + others : "");
    }
    function writeHash() {
      var params = new URLSearchParams();
      Object.keys(state).forEach(function (k) { if (state[k]) params.set(k === "q" ? "q" : k, state[k]); });
      if (selected) params.set("call", selected.id);
      if (selected && selectedTurn !== null) params.set("turn", String(selectedTurn));
      var qs = params.toString();
      history.replaceState(null, "", "#calls" + (qs ? "?" + qs : ""));
    }
    function syncControls() {
      $$("button", seg).forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.dataset.v === state.verdict));
      });
      ruleSel.value = state.rule; sevSel.value = state.severity; verSel.value = state.version;
      if (search.value !== state.q) search.value = state.q;
      clear.hidden = !(state.verdict || state.rule || state.severity || state.version || state.q);
    }
    function renderList() {
      shown = calls.filter(matches);
      var fragment = document.createDocumentFragment();
      shown.slice(0, limit).forEach(function (c) {
        var row = el("button", "call-row");
        row.type = "button";
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", String(c === selected));
        row.dataset.id = c.id;
        var top = el("span", "cr-top");
        top.append(dot(VERDICT[c.v][0]), el("span", "mono cr-id", c.id), el("span", "cr-time", when(c.t)));
        row.append(top, el("span", "cr-line", summary(c)));
        row.addEventListener("click", function () { select(c); });
        fragment.appendChild(row);
      });
      if (shown.length > limit) {
        var more = el("button", "more-btn", "Show " + Math.min(PAGE, shown.length - limit) + " more");
        more.type = "button";
        more.addEventListener("click", function () { limit += PAGE; renderList(); });
        fragment.appendChild(more);
      }
      if (!shown.length) {
        var box = el("div", "list-empty");
        box.append(el("p", "", calls.length ? "No calls match these filters." : "No calls in this audit."));
        if (calls.length) {
          var reset = el("button", "text-btn", "Clear filters");
          reset.type = "button";
          reset.addEventListener("click", clearAll);
          box.append(reset);
        }
        fragment.appendChild(box);
      }
      list.replaceChildren(fragment);
      var total = calls.length < data.total ? " of " + calls.length + " shown here" : "";
      count.textContent = shown.length.toLocaleString() + (shown.length === 1 ? " call" : " calls") + total;
    }
    function markRows() {
      $$(".call-row", list).forEach(function (row) {
        row.setAttribute("aria-selected", String(selected && row.dataset.id === selected.id));
      });
    }

    function findingAt(c, turn, rule) {
      return c.f.filter(function (f) { return f.i === turn && (!rule || f.r === rule); });
    }
    function renderTranscript(c) {
      var head = el("div", "t-head");
      var heading = el("div", "t-title");
      var pill = el("span", "pill");
      pill.append(dot(VERDICT[c.v][0]), document.createTextNode(VERDICT[c.v][1]));
      heading.append(el("h2", "", c.id), pill);
      var meta = [c.p, c.l, "agent " + c.av, when(c.t), c.d !== null ? clock(c.d) + " long" : ""];
      head.append(heading, el("p", "t-meta", meta.filter(Boolean).join(" · ")));
      if (c.dr.length) head.append(el("p", "t-warn", "Rules in fail-closed mode on this call: " + c.dr.join(", ")));
      var body = el("ol", "turns");
      var items = c.turns.map(function (t, n) { return { t: t.ts, n: n, turn: t }; });
      var timed = c.turns.every(function (t) { return t.ts !== null; });
      c.ev.forEach(function (e, n) {
        items.push({ t: timed && e.t !== null ? e.t : Infinity, n: 1e6 + n, ev: e });
      });
      if (timed) items.sort(function (a, b) { return (a.t - b.t) || (a.n - b.n); });
      items.forEach(function (item) {
        if (item.ev) {
          body.appendChild(el("li", "event", (item.ev.t !== null ? clock(item.ev.t) + "  " : "") + item.ev.x));
          return;
        }
        var t = item.turn;
        var li = el("li", "turn " + (t.sp === "A" ? "agent" : "customer") + (t.flag ? " flag-" + t.flag : ""));
        li.dataset.turn = String(t.i);
        var who = el("span", "who");
        who.append(el("span", "who-name", t.sp === "A" ? "Agent" : "Customer"));
        var time = el("span", "who-time", t.ts !== null ? clock(t.ts) : "#" + t.i);
        if (t.asr !== null) time.title = "Speech recognition confidence " + t.asr.toFixed(2);
        who.append(time);
        var text = el("span", "turn-text");
        t.seg.forEach(function (piece) {
          if (!piece[1]) { text.appendChild(document.createTextNode(piece[0])); return; }
          var rules = piece[1].split(",");
          var hits = [];
          rules.forEach(function (r) { hits = hits.concat(findingAt(c, t.i, r)); });
          var violation = hits.some(function (f) { return f.o === "violation"; });
          var mark = el("mark", violation ? "v" : "u", piece[0]);
          mark.tabIndex = 0;
          mark.dataset.turn = String(t.i);
          mark.dataset.rules = piece[1];
          var lines = [];
          hits.forEach(function (f) { lines.push(title(f.r) + " (" + f.r + ")", f.m); });
          mark.addEventListener("mouseenter", function () { showTip(mark, lines); });
          mark.addEventListener("focus", function () { showTip(mark, lines); });
          mark.addEventListener("mouseleave", hideTip);
          mark.addEventListener("blur", hideTip);
          mark.addEventListener("click", function () { focusFinding(t.i, rules); });
          mark.addEventListener("keydown", function (e) {
            if (e.key === "Enter") focusFinding(t.i, rules);
          });
          text.appendChild(mark);
        });
        if (t.asr !== null && t.asr < data.asr_trust) {
          text.appendChild(el("span", "asr-low", "low ASR " + t.asr.toFixed(2)));
        }
        li.append(who, text);
        body.appendChild(li);
      });
      detail.replaceChildren(head, body);
      detail.scrollTop = 0;
    }
    function nextStep(c, f) {
      var hint = RULES[f.r] && RULES[f.r].h;
      if (f.o === "violation") {
        return "Confirm the evidence, then record it against agent " + c.av + "."
          + (hint ? " Expected behaviour: " + hint : "");
      }
      if (f.i !== null) {
        return "Read turn " + f.i + " (listen to the audio if speech recognition was unsure), "
          + "then mark it a violation or clear it.";
      }
      return "Check the call's inputs, then mark it a violation or clear it.";
    }
    function renderFindings(c) {
      if (!c.f.length) {
        var box = el("div", "empty");
        box.append(el("p", "empty-title", "No findings"),
                   el("p", "", "Every rule that applies to this call passed."));
        side.replaceChildren(box);
        return;
      }
      var violations = c.f.filter(function (f) { return f.o === "violation"; }).length;
      var review = c.f.length - violations;
      var parts = [];
      if (violations) parts.push(violations + (violations === 1 ? " violation" : " violations"));
      if (review) parts.push(review + " to review");
      var nodes = [el("div", "side-head", parts.join(" · "))];
      c.f.slice().sort(function (a, b) {
        return (a.o === "violation" ? 0 : 1) - (b.o === "violation" ? 0 : 1)
          || RANK[a.s] - RANK[b.s] || ((a.i === null ? -1 : a.i) - (b.i === null ? -1 : b.i));
      }).forEach(function (f) {
        var box = el("article", "finding");
        box.tabIndex = 0;
        box.dataset.rule = f.r;
        box.dataset.turn = f.i === null ? "" : String(f.i);
        var heading = el("h3", "f-title");
        heading.append(dot(f.s), el("span", "", title(f.r)));
        var meta = el("p", "f-meta");
        meta.append(el("span", f.o === "violation" ? "v" : "u", f.o === "violation" ? "Violation" : "Needs review"),
                    document.createTextNode(" · " + f.s + " · " + (TIER[f.tier] || f.tier)
                      + " · confidence " + f.k.toFixed(2) + " · " + f.r));
        var dl = el("dl", "f-body");
        function row(label, value) {
          var wrap = el("div");
          var dd = el("dd");
          if (typeof value === "string") dd.textContent = value; else dd.append(value);
          wrap.append(el("dt", "", label), dd);
          dl.append(wrap);
        }
        row("What happened", f.m);
        if (f.i !== null) {
          var evidence = el("span");
          var jump = el("button", "jump", "Turn " + f.i);
          jump.type = "button";
          jump.addEventListener("click", function (e) { e.stopPropagation(); goTurn(f.i, f.r); });
          evidence.append(jump);
          if (f.e) { evidence.append(document.createTextNode("  ")); evidence.append(el("q", "", f.e)); }
          row("Evidence", evidence);
        } else {
          row("Evidence", "The whole call (call metadata or history)");
        }
        if (f.c) row("Rule reference", f.c);
        row("Next step", nextStep(c, f));
        box.append(heading, meta, dl);
        box.addEventListener("click", function () { if (f.i !== null) goTurn(f.i, f.r); else activate(box); });
        box.addEventListener("keydown", function (e) {
          if (e.key === "Enter" && f.i !== null) goTurn(f.i, f.r);
        });
        nodes.push(box);
      });
      side.replaceChildren.apply(side, nodes);
      side.scrollTop = 0;
    }
    function activate(box) {
      $$(".finding.active", side).forEach(function (b) { b.classList.remove("active"); });
      if (box) box.classList.add("active");
    }
    function goTurn(turn, rule) {
      selectedTurn = turn;
      writeHash();
      var li = $('[data-turn="' + turn + '"].turn', detail);
      if (li) {
        li.scrollIntoView({ block: "center", behavior: reduced ? "auto" : "smooth" });
        li.classList.add("pulse");
        setTimeout(function () { li.classList.remove("pulse"); }, 1200);
      }
      var match = $$(".finding", side).filter(function (b) {
        return b.dataset.turn === String(turn) && (!rule || b.dataset.rule === rule);
      })[0];
      activate(match || null);
    }
    function focusFinding(turn, rules) {
      var match = $$(".finding", side).filter(function (b) {
        return b.dataset.turn === String(turn) && rules.indexOf(b.dataset.rule) !== -1;
      })[0];
      if (!match) return;
      activate(match);
      match.scrollIntoView({ block: "nearest", behavior: reduced ? "auto" : "smooth" });
      match.focus({ preventScroll: true });
    }
    function reveal(c) {
      // keep the chosen call visible in the list without moving the page
      var index = shown.indexOf(c);
      if (index === -1) return;
      if (index >= limit) { limit = index + 1; renderList(); }
      var row = $('.call-row[data-id="' + c.id + '"]', list);
      if (!row) return;
      var top = row.getBoundingClientRect().top - list.getBoundingClientRect().top;
      if (top < 0 || top + row.offsetHeight > list.clientHeight) {
        list.scrollTop += top - list.clientHeight / 3;
      }
    }
    function select(c, turn, rule) {
      selected = c;
      selectedTurn = null;
      markRows();
      hideTip();
      renderTranscript(c);
      renderFindings(c);
      writeHash();
      if (turn !== undefined && turn !== null) goTurn(turn, rule);
    }
    function showNothing() {
      selected = null;
      var box = el("div", "empty");
      box.append(el("p", "empty-title", "No call selected"),
                 el("p", "", "Change the filters to find calls, then pick one to read it."));
      detail.replaceChildren(box);
      var side2 = el("div", "empty");
      side2.append(el("p", "empty-title", "Findings"), el("p", "", "Nothing to show."));
      side.replaceChildren(side2);
    }
    function refresh() {
      limit = PAGE;
      syncControls();
      renderList();
      if (!selected || shown.indexOf(selected) === -1) {
        if (shown.length) select(shown[0]); else { showNothing(); writeHash(); }
      } else {
        writeHash();
      }
    }
    function clearAll() {
      state = { verdict: "", rule: "", severity: "", version: "", q: "" };
      refresh();
    }
    seg.addEventListener("click", function (event) {
      var button = event.target.closest("button");
      if (!button) return;
      state.verdict = button.dataset.v;
      refresh();
    });
    ruleSel.addEventListener("change", function () { state.rule = ruleSel.value; refresh(); });
    sevSel.addEventListener("change", function () { state.severity = sevSel.value; refresh(); });
    verSel.addEventListener("change", function () { state.version = verSel.value; refresh(); });
    var typing = null;
    search.addEventListener("input", function () {
      clearTimeout(typing);
      typing = setTimeout(function () { state.q = search.value; refresh(); }, 120);
    });
    clear.addEventListener("click", clearAll);
    function step(delta) {
      if (!shown.length) return;
      var index = selected ? shown.indexOf(selected) : -1;
      var next = shown[Math.max(0, Math.min(shown.length - 1, index + delta))];
      select(next);
      reveal(next);
    }
    document.addEventListener("keydown", function (e) {
      if (current !== "calls" || e.metaKey || e.ctrlKey || e.altKey) return;
      var tag = (e.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "select" || tag === "textarea") {
        if (e.key === "Escape") e.target.blur();
        return;
      }
      if (e.key === "/") { e.preventDefault(); search.focus(); }
      else if (e.key === "j" || e.key === "ArrowDown") { e.preventDefault(); step(1); }
      else if (e.key === "k" || e.key === "ArrowUp") { e.preventDefault(); step(-1); }
    });
    handlers.calls = function (params) {
      state = {
        verdict: params.get("verdict") || "", rule: params.get("rule") || "",
        severity: params.get("severity") || "", version: params.get("version") || "",
        q: params.get("q") || ""
      };
      limit = PAGE;
      syncControls();
      renderList();
      var id = params.get("call");
      var wanted = id ? calls.filter(function (c) { return c.id === id; })[0] : null;
      var turn = params.get("turn");
      if (wanted) {
        select(wanted, turn === null ? null : Number(turn), params.get("rule") || null);
        reveal(wanted);
      } else if (shown.length) {
        select(shown[0]);
      } else {
        showNothing();
      }
    };
  })();

  // generic tooltips for elements that carry data-tip
  $$("[data-tip]").forEach(function (node) {
    node.addEventListener("mouseenter", function () { showTip(node, [node.dataset.tip]); });
    node.addEventListener("mouseleave", hideTip);
  });
  window.addEventListener("scroll", hideTip, { passive: true });

  route();
})();
"""
