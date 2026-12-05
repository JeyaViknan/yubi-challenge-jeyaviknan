"""The report's inline stylesheet and script. No external assets: the page works offline.

A light console: design tokens first (surfaces, text, one accent for interactive elements),
then the shell, the page anatomy every section shares (header, key figures, panels), and
the pieces each section adds. Colour carries meaning only through the status tokens:
red for failed or critical, amber for review or major, green for passed or healthy.

The script builds every piece of call data into the page with `textContent`, never
`innerHTML`, so a transcript cannot inject markup or script into the report.
"""

CSS = r"""
:root {
  --bg: #f5f5f7; --surface: #fff; --surface-2: #fafafb; --hover: #f0f0f3;
  --line: #e3e3e8; --line-2: #d2d2d7;
  --text: #1d1d1f; --text-2: #424245; --text-3: #6e6e73;
  --accent: #0066cc; --accent-strong: #0052a3; --accent-bg: #ebf3fc;
  --bad: #c9252d; --bad-bg: #fdf0f0; --bad-line: #f1c7c9; --bad-tint: #fbdcdc;
  --warn: #8f5f00; --warn-fill: #dc9b0a; --warn-bg: #fdf7e6; --warn-line: #eedb9f; --warn-tint: #fbeec6;
  --ok: #1a7f37; --ok-fill: #30a14e; --ok-bg: #edf7ef; --ok-line: #bfe0c7;
  --neutral: #a1a1a6; --track: #ebebef;
  --s1: #0066cc; --s2: #0e8a8a;
  --sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  --r: 6px; --r-lg: 8px; --side-w: 236px;
}
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--bg); color: var(--text); font: 13px/1.5 var(--sans);
  -webkit-font-smoothing: antialiased; }
h1, h2, h3, p, ul, ol, dl, dd, figure, blockquote { margin: 0; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 3px; }
button, input, select { font: inherit; color: inherit; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.mono, code { font-family: var(--mono); font-size: .92em; }
code { word-break: break-all; }
.muted { color: var(--text-3); }
.ok-text { color: var(--ok); } .warn-text { color: var(--warn); } .bad-text { color: var(--bad); }
.num, .kpi-value, .fig-n, .p-n, .cell-n, .insp-n { font-variant-numeric: tabular-nums; }
kbd { display: inline-block; min-width: 18px; padding: 0 4px; font: 500 11px/16px var(--mono); text-align: center;
  color: var(--text-2); background: var(--surface); border: 1px solid var(--line-2); border-bottom-width: 2px; border-radius: 4px; }
p.note { margin-top: 8px; font-size: 12.5px; }

/* shell */
.app { display: grid; grid-template-columns: var(--side-w) minmax(0, 1fr); min-height: 100vh; }
.side { position: sticky; top: 0; height: 100vh; overflow-y: auto; display: flex; flex-direction: column; gap: 14px;
  padding: 14px 12px 12px; background: var(--surface); border-right: 1px solid var(--line); }
.brand { display: flex; align-items: center; gap: 8px; padding: 4px 8px; color: var(--text); font-size: 15px;
  font-weight: 600; letter-spacing: -.01em; }
.brand:hover { text-decoration: none; }
.logo { width: 22px; height: 22px; flex: none; }
.ctx { padding: 10px 12px; background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--r); }
.ctx-label { font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--text-3); }
.ctx-title { margin-top: 2px; font-weight: 600; }
.ctx-sub { font-size: 12px; color: var(--text-3); }
.nav { display: flex; flex-direction: column; gap: 1px; }
.nav a { display: flex; align-items: center; gap: 10px; padding: 7px 10px; border-radius: var(--r); color: var(--text-2); font-weight: 500; }
.nav a:hover { background: var(--hover); color: var(--text); text-decoration: none; }
.nav a[aria-current="page"] { background: var(--accent-bg); color: var(--accent); }
.nav-ico { width: 16px; height: 16px; flex: none; }
.nav-label { flex: 1; }
.nav-n { padding: 0 7px; font-size: 11px; line-height: 18px; color: var(--text-3); background: var(--hover); border-radius: 9px;
  font-variant-numeric: tabular-nums; }
.nav a[aria-current="page"] .nav-n { background: var(--surface); color: var(--accent); }
.side-health { display: flex; align-items: center; gap: 8px; padding: 7px 10px; font-size: 12px; font-weight: 500;
  border: 1px solid var(--line); border-radius: var(--r); color: var(--text-2); }
.side-health:hover { text-decoration: none; }
.side-health.ok { color: var(--ok); background: var(--ok-bg); border-color: var(--ok-line); }
.side-health.bad { color: var(--bad); background: var(--bad-bg); border-color: var(--bad-line); }
.side-foot { margin-top: auto; padding: 0 8px; font-size: 11px; line-height: 1.7; color: var(--text-3); }
.main { min-width: 0; padding: 24px 32px 56px; }
.page { max-width: 1520px; }
.js .page { display: none; }
.js .page.active { display: block; }
html:not(.js) .page + .page { margin-top: 48px; padding-top: 32px; border-top: 1px solid var(--line-2); }

/* page anatomy */
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; margin-bottom: 16px; }
.crumb { margin-bottom: 2px; font-size: 12px; color: var(--text-3); }
.page-head h1 { font-size: 22px; font-weight: 600; line-height: 1.3; letter-spacing: -.015em; }
.ph-desc { max-width: 84ch; margin-top: 4px; color: var(--text-2); }
.ph-aside { flex: none; }
.ph-stats { display: flex; gap: 6px; }
.ph-stat { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; font-size: 12px; color: var(--text-2);
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--r); }
.ph-stat:hover { border-color: var(--line-2); text-decoration: none; }
.ph-stat-n { font-weight: 600; color: var(--text); font-variant-numeric: tabular-nums; }

.banner { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; padding: 10px 14px;
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); }
.banner.ok { background: var(--ok-bg); border-color: var(--ok-line); }
.banner.bad { background: var(--bad-bg); border-color: var(--bad-line); }
.banner.warn { background: var(--warn-bg); border-color: var(--warn-line); }
.banner-ico { position: relative; flex: none; width: 20px; height: 20px; border-radius: 50%; background: var(--neutral); }
.banner-ico.ok { background: var(--ok-fill); } .banner-ico.bad { background: var(--bad); } .banner-ico.warn { background: var(--warn-fill); }
.banner-ico::after { content: "\2013"; position: absolute; inset: 0; display: grid; place-items: center;
  color: #fff; font-size: 12px; font-weight: 700; line-height: 1; }
.banner-ico.ok::after { content: "\2713"; }
.banner-ico.bad::after, .banner-ico.warn::after { content: "!"; }
.banner-text { flex: 1; min-width: 0; }
.banner-title { font-weight: 600; }
.banner-text p + p { color: var(--text-2); font-size: 12.5px; }
.banner .go { flex: none; }

.kpis { display: grid; grid-template-columns: repeat(var(--n, 6), minmax(0, 1fr)); margin-bottom: 16px; overflow: hidden;
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); }
.kpi { display: flex; flex-direction: column; min-width: 0; margin: -1px 0 0 -1px; padding: 12px 16px 13px; color: inherit;
  border-left: 1px solid var(--line); border-top: 1px solid var(--line); }
a.kpi:hover { background: var(--surface-2); text-decoration: none; }
.kpi-label { display: flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 500; color: var(--text-3); }
a.kpi .kpi-label::after { content: "\203A"; margin-left: auto; font-size: 15px; line-height: 1; color: var(--text-3); opacity: 0; }
a.kpi:hover .kpi-label::after, a.kpi:focus-visible .kpi-label::after { opacity: 1; }
.kpi-value { margin-top: 2px; font-size: 22px; font-weight: 600; line-height: 1.3; letter-spacing: -.01em; color: var(--text); }
.kpi-sub { font-size: 12px; line-height: 1.4; color: var(--text-3); }
.kpi-verdicts { grid-column: span 3; padding: 0; }
.vstats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.vstat { display: flex; flex-direction: column; min-width: 0; padding: 12px 16px 6px; color: inherit; }
.vstat:hover { background: var(--surface-2); text-decoration: none; }
.vstat .kpi-label::after { content: "\203A"; margin-left: auto; font-size: 15px; line-height: 1; color: var(--text-3); opacity: 0; }
.vstat:hover .kpi-label::after, .vstat:focus-visible .kpi-label::after { opacity: 1; }
.vkey { flex: none; width: 8px; height: 8px; border-radius: 2px; }
.vstat-p { margin-left: 6px; font-size: 12.5px; font-weight: 500; letter-spacing: 0; color: var(--text-3); }
.vbar { display: flex; gap: 2px; height: 6px; margin: 2px 16px 15px; overflow: hidden; border-radius: 3px; }
.vseg { flex-basis: 0; min-width: 2px; }
.v-fail { background: var(--bad); } .v-review { background: var(--warn-fill); } .v-pass { background: #a9d6b5; }
.seg-fail { background: var(--bad); } .seg-review { background: var(--warn-fill); } .seg-pass { background: var(--ok-fill); }

.panel { min-width: 0; margin-bottom: 16px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); }
.panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; padding: 12px 16px;
  border-bottom: 1px solid var(--line); }
.panel-title { font-size: 14px; font-weight: 600; line-height: 1.4; }
.panel-sub { margin-top: 1px; font-size: 12px; color: var(--text-3); }
.panel-actions { display: flex; flex: none; align-items: center; gap: 12px; font-size: 12px; color: var(--text-3); }
.panel-body { padding: 14px 16px; }
.panel-body.flush { padding: 0; }
.panel-foot { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; padding: 10px 16px;
  font-size: 12px; border-top: 1px solid var(--line); }
.grid-main { display: grid; grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr); gap: 16px; align-items: start; }
.col { min-width: 0; }
.charts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; align-items: start; margin-bottom: 16px; }
.charts > .panel { margin-bottom: 0; }
.chart-panel .panel-body { display: flex; flex-direction: column; gap: 10px; }
.caption { font-size: 12.5px; line-height: 1.55; color: var(--text-2); }
.caption strong { font-weight: 600; color: var(--text); }
.callout { padding: 10px 12px; color: var(--text-2); background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--r); }
.panel-foot .callout { width: 100%; }
.go { font-weight: 500; }
.go::after { content: " \2192"; }
.key { display: inline-flex; align-items: center; gap: 6px; }

/* status vocabulary */
.dot { display: inline-block; flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--neutral); }
.dot.ok, .dot.pass { background: var(--ok-fill); }
.dot.warn, .dot.review, .dot.major { background: var(--warn-fill); }
.dot.bad, .dot.fail, .dot.critical { background: var(--bad); }
.dot.minor { background: #8e8e93; }
.chip { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 500; color: var(--text-2); white-space: nowrap; }
.chip.ok { color: var(--ok); } .chip.bad, .chip.critical { color: var(--bad); } .chip.warn, .chip.major { color: var(--warn); }
.badge { display: inline-flex; align-items: center; padding: 0 8px; font-size: 12px; font-weight: 600; line-height: 20px;
  border: 1px solid var(--line-2); border-radius: 4px; color: var(--text-2); background: var(--surface-2); white-space: nowrap; }
.badge.bad { color: var(--bad); background: var(--bad-bg); border-color: var(--bad-line); }
.badge.warn { color: var(--warn); background: var(--warn-bg); border-color: var(--warn-line); }
.badge.ok { color: var(--ok); background: var(--ok-bg); border-color: var(--ok-line); }
.tag { display: inline-block; padding: 0 6px; font-size: 11px; font-weight: 500; line-height: 18px; color: var(--text-2);
  background: var(--hover); border-radius: 4px; white-space: nowrap; }
.tag.warn { color: var(--warn); background: var(--warn-bg); }
.meter { position: relative; display: inline-block; width: 100%; max-width: 240px; height: 6px; vertical-align: middle;
  background: var(--track); border-radius: 3px; }
.meter i { position: absolute; top: 0; bottom: 0; left: 0; background: var(--accent); border-radius: 3px; }
.meter.ok i { background: var(--ok-fill); } .meter.warn i { background: var(--warn-fill); } .meter.bad i { background: var(--bad); }
.meter b { position: absolute; top: -3px; bottom: -3px; width: 2px; margin-left: -1px; background: var(--text); border-radius: 1px; }
.chev { display: inline-block; flex: none; width: 7px; height: 7px; border-right: 1.5px solid var(--text-3);
  border-bottom: 1.5px solid var(--text-3); transform: rotate(-45deg); transition: transform .15s ease; }
details[open] > summary .chev { transform: rotate(45deg); }

/* disclosures */
.about > summary, .more > summary, .f-more > summary { display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
  list-style: none; font-size: 12px; font-weight: 500; }
.about > summary::-webkit-details-marker, .more > summary::-webkit-details-marker,
.f-more > summary::-webkit-details-marker, .check-row > summary::-webkit-details-marker { display: none; }
.about > summary { color: var(--text-2); }
.about > summary:hover { color: var(--text); }
.about .i { display: inline-grid; place-items: center; width: 15px; height: 15px; font: 600 10px/1 var(--sans);
  color: var(--text-3); border: 1px solid var(--line-2); border-radius: 50%; }
.about-body { max-width: 92ch; margin-top: 8px; font-size: 12.5px; line-height: 1.55; color: var(--text-2); }
.about-body p + p { margin-top: 6px; }
.more > summary { color: var(--accent); }
.more-body { width: 100%; margin-top: 10px; }
.panel-foot .more, .panel-foot .about { width: 100%; }
.more-body .table-wrap { border: 1px solid var(--line); border-radius: var(--r); }

/* tables */
.table-wrap { overflow-x: auto; position: relative; } /* keeps .sr labels inside the scroll box */
table.data { width: 100%; border-collapse: collapse; }
.data th, .data td { padding: 8px 12px; text-align: left; vertical-align: middle; border-bottom: 1px solid var(--line); }
.data thead th { font-size: 12px; font-weight: 600; color: var(--text-3); white-space: nowrap; background: var(--surface-2); }
.data tbody th { font-weight: 400; }
.data tbody tr:last-child > * { border-bottom: 0; }
.data th:first-child, .data td:first-child { padding-left: 16px; }
.data th:last-child, .data td:last-child { padding-right: 16px; }
.data .num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.data.compact th, .data.compact td { padding: 5px 10px; }
.data.compact th:first-child, .data.compact td:first-child { padding-left: 12px; }
.t-strong { display: block; font-weight: 500; color: var(--text); }
.t-sub { display: block; font-size: 12px; color: var(--text-3); }
.ci { margin-left: 6px; font-size: 11.5px; color: var(--text-3); white-space: nowrap; }
.na { color: var(--text-3); }
.bar-cell { width: 30%; min-width: 120px; }
.catch-table tbody th { width: 28%; vertical-align: top; }
.catch-table tr.group-start > * { border-top: 1px solid var(--line); }
.empty { max-width: 52ch; margin: 0 auto; padding: 32px 20px; text-align: center; color: var(--text-3); }
.empty-title { margin-bottom: 4px; font-weight: 600; color: var(--text-2); }
.list-head { display: grid; gap: 12px; padding: 7px 16px; font-size: 12px; font-weight: 600; color: var(--text-3);
  background: var(--surface-2); border-bottom: 1px solid var(--line); }
.list-head .num { text-align: right; }

/* toolbar and controls */
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
.search { position: relative; flex: 1 1 220px; max-width: 320px; }
.search::before { content: ""; position: absolute; top: 9px; left: 10px; width: 8px; height: 8px;
  border: 1.5px solid var(--text-3); border-radius: 50%; }
.search::after { content: ""; position: absolute; top: 19px; left: 18px; width: 5px; height: 1.5px; background: var(--text-3);
  transform: rotate(45deg); transform-origin: left center; }
.search input { width: 100%; height: 30px; padding: 0 34px 0 30px; background: var(--surface); border: 1px solid var(--line-2);
  border-radius: var(--r); }
.search kbd { position: absolute; top: 6px; right: 8px; }
.search input::placeholder { color: var(--text-3); }
select { height: 30px; padding: 0 28px 0 10px; color: var(--text); background-color: var(--surface);
  background-image: linear-gradient(45deg, transparent 50%, var(--text-3) 50%), linear-gradient(135deg, var(--text-3) 50%, transparent 50%);
  background-position: calc(100% - 15px) 13px, calc(100% - 10px) 13px; background-size: 5px 5px; background-repeat: no-repeat;
  border: 1px solid var(--line-2); border-radius: var(--r); -webkit-appearance: none; appearance: none; cursor: pointer; }
.toolbar select { max-width: 210px; text-overflow: ellipsis; }
input:hover, select:hover { border-color: #b8b8bf; }
.seg { display: inline-flex; overflow: hidden; background: var(--surface); border: 1px solid var(--line-2); border-radius: var(--r); }
.seg button { height: 28px; padding: 0 12px; font-size: 12.5px; font-weight: 500; color: var(--text-2); background: none;
  border: 0; border-left: 1px solid var(--line-2); cursor: pointer; }
.seg button:first-child { border-left: 0; }
.seg button:hover { background: var(--hover); }
.seg button[aria-pressed="true"] { color: var(--accent); background: var(--accent-bg); }
.toggle { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.toggle input { accent-color: var(--accent); }
.toolbar-count { margin-left: auto; font-size: 12px; color: var(--text-3); }
.text-btn { padding: 0 4px; font-size: 12.5px; color: var(--accent); background: none; border: 0; cursor: pointer; }
.btn { display: inline-flex; align-items: center; justify-content: center; height: 30px; padding: 0 12px; font-weight: 500;
  color: var(--text); background: var(--surface); border: 1px solid var(--line-2); border-radius: var(--r); cursor: pointer; }
.btn:hover { text-decoration: none; background: var(--hover); }
.btn.primary { color: #fff; background: var(--accent); border-color: var(--accent); }
.btn.primary:hover { background: var(--accent-strong); }
.icon-btn { position: relative; width: 28px; height: 28px; padding: 0; color: var(--text-3); background: none;
  border: 1px solid transparent; border-radius: var(--r); cursor: pointer; }
.icon-btn:hover { background: var(--hover); color: var(--text); }
.icon-btn.close::before, .icon-btn.close::after { content: ""; position: absolute; top: 13px; left: 7px; width: 13px;
  height: 1.5px; background: currentColor; transform: rotate(45deg); }
.icon-btn.close::after { transform: rotate(-45deg); }

/* overview */
.issues, .health-list, .p-list, .examples, .plain { padding: 0; list-style: none; }
.issue-head, .issue { grid-template-columns: 112px minmax(0, 1fr) 84px 76px 10px; }
.issues li + li, .health-list li + li { border-top: 1px solid var(--line); }
.issue { display: grid; gap: 12px; align-items: center; padding: 10px 16px; color: inherit; }
.issue:hover, .health-list a:hover, .versions a:hover { background: var(--surface-2); text-decoration: none; }
.is-main { min-width: 0; }
.is-title { display: block; font-weight: 500; }
.is-sub { display: block; overflow: hidden; font-size: 12px; color: var(--text-3); white-space: nowrap; text-overflow: ellipsis; }
.is-figure { display: flex; flex-direction: column; align-items: flex-end; text-align: right; }
.fig-n { font-weight: 600; }
.fig-l { font-size: 11.5px; color: var(--text-3); }
.spark { display: flex; align-items: flex-end; gap: 2px; width: 84px; height: 22px; }
.spark i { flex: 1; min-height: 2px; background: var(--bad); border-radius: 1px; opacity: .8; }
.spark i.zero { height: 2px; background: var(--line-2); opacity: 1; }
.health-list a { display: grid; grid-template-columns: 8px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 9px 16px; color: inherit; }
.h-title { font-weight: 500; }
.h-result { font-size: 12px; color: var(--text-3); text-align: right; font-variant-numeric: tabular-nums; }
.p-list { padding: 6px 0; }
.p-list li { display: grid; grid-template-columns: 92px minmax(0, 1fr) 48px; gap: 10px; align-items: center; padding: 4px 16px; }
.p-label { font-size: 12px; color: var(--text-2); }
.p-n { font-weight: 500; text-align: right; }
.p-sub { margin-left: auto; font-size: 12px; color: var(--text-3); }
.mini-bar { display: flex; height: 8px; overflow: hidden; background: var(--track); border-radius: 2px; }
.versions { padding: 0 0 4px; }
.versions li { display: block; padding: 0; }
.versions a { display: flex; align-items: center; gap: 8px; padding: 7px 16px; color: inherit; }
.versions .p-n { min-width: 52px; }
.sub-head { padding: 10px 16px 4px; font-size: 12px; font-weight: 600; color: var(--text-3); border-top: 1px solid var(--line); }
.pad { padding: 12px 16px; }

/* integrity */
.check-row + .check-row { border-top: 1px solid var(--line); }
.check-row > summary, .checks-head { grid-template-columns: 104px minmax(0, 1fr) minmax(110px, auto) 10px; }
.check-row > summary { display: grid; gap: 12px; align-items: center; padding: 10px 16px; cursor: pointer; list-style: none; }
.check-row > summary:hover { background: var(--surface-2); }
.cr-main { min-width: 0; }
.cr-title { display: block; font-weight: 500; }
.cr-what { display: block; font-size: 12px; color: var(--text-3); }
.cr-result { color: var(--text-2); text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.cr-detail { padding: 2px 16px 16px 132px; color: var(--text-2); }
.cr-detail > * + * { margin-top: 10px; }
.cr-detail .table-wrap { border: 1px solid var(--line); border-radius: var(--r); }
.plain { display: grid; gap: 4px; }
.plain .mono { display: inline-block; min-width: 34px; color: var(--text-3); }
.hash code { color: var(--text); }

.db-head, .db-row { display: grid; grid-template-columns: minmax(200px, 1.3fr) minmax(160px, 2fr) 120px 44px 112px;
  gap: 16px; align-items: center; padding: 0 16px; }
.db-head { padding-top: 8px; padding-bottom: 8px; }
.db-scale { position: relative; height: 16px; }
.db-scale span { position: absolute; top: 0; transform: translateX(-50%); }
.db-scale span:first-child { transform: none; } .db-scale span:last-child { transform: translateX(-100%); }
.db-list { margin: 0; padding: 0; list-style: none; }
.db-row { padding-top: 7px; padding-bottom: 7px; border-top: 1px solid var(--line); color: var(--text-3); }
.db-row.bad { color: var(--text); background: var(--bad-bg); }
.db-title { display: block; color: var(--text-2); }
.db-row.bad .db-title { font-weight: 600; color: var(--text); }
.db-track { position: relative; height: 14px; background: linear-gradient(var(--line), var(--line)) 0 50% / 100% 1px no-repeat; }
.db-line { position: absolute; top: 6px; height: 2px; background: var(--neutral); }
.db-row.up .db-line { background: var(--warn-fill); }
.db-row.bad .db-line { background: var(--bad); }
.db-dot { position: absolute; top: 3px; width: 8px; height: 8px; margin-left: -4px; border-radius: 50%; }
.db-dot.base { background: var(--surface); box-shadow: inset 0 0 0 1.5px var(--text-3); }
.db-dot.now { background: var(--text-3); }
.db-row.bad .db-dot.now { background: var(--bad); }
.db-row.bad .db-dot.base { box-shadow: inset 0 0 0 1.5px var(--text-2); }
.db-rates { white-space: nowrap; }

/* rules */
.split-view { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; align-items: start; }
.split-view.open { grid-template-columns: minmax(0, 1fr) minmax(400px, 500px); }
.split-view > .panel { margin-bottom: 0; }
.rules-table tbody tr { cursor: pointer; }
.rules-table tbody tr:hover { background: var(--surface-2); }
.rules-table tbody tr.is-selected { background: var(--accent-bg); }
.rules-table tbody tr.is-selected td:first-child { box-shadow: inset 3px 0 0 var(--accent); }
.rules-table tbody tr:focus-visible { outline-offset: -2px; }
.rules-table td:first-child { min-width: 220px; }
.sort { display: inline-flex; align-items: center; gap: 4px; padding: 0; font-size: 12px; font-weight: 600; color: var(--text-3);
  background: none; border: 0; cursor: pointer; }
.sort:hover { color: var(--text); }
th[aria-sort="ascending"] .sort, th[aria-sort="descending"] .sort { color: var(--text); }
th[aria-sort="ascending"] .sort::after { content: "\2191"; }
th[aria-sort="descending"] .sort::after { content: "\2193"; }
.chev-cell { width: 28px; text-align: right; }
.calls-cell { display: inline-flex; align-items: center; justify-content: flex-end; gap: 10px; }
.calls-cell .meter { width: 56px; }
.cell-stack { display: flex; flex-direction: column; align-items: flex-end; min-width: 46px; line-height: 1.3; }
.cell-n { font-weight: 500; }
.cell-sub { font-size: 11.5px; color: var(--text-3); }
.cov-cell .by-split { display: inline-flex; align-items: center; gap: 8px; }
.cov-cell .meter { width: 72px; }
.profile-cell { white-space: nowrap; }
.strip { position: relative; display: inline-block; width: 104px; height: 20px; vertical-align: middle;
  background: var(--surface-2); border: 1px solid var(--line); border-radius: 4px; }
.strip b { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--line-2); }
.strip-80 { left: 80%; } .strip-95 { left: 95%; }
.sd { position: absolute; display: inline-block; width: 6px; height: 6px; margin-left: -3px; border-radius: 50%; }
.sd-dev { background: #0066cc; }
.sd-heldout { background: #5a9ee0; box-shadow: inset 0 0 0 1px #2b78c9; }
.sd-redteam { background: #fff; box-shadow: inset 0 0 0 1.5px #0066cc; }
.sd-keys { display: inline-flex; gap: 3px; margin-left: 4px; vertical-align: 1px; }
.sd-keys .sd { position: static; margin: 0; }
.meter-n { min-width: 46px; text-align: right; font-variant-numeric: tabular-nums; }
html:not(.js) .by-split:not([data-split="all"]) { display: none; }
.split-view.open .hide-sm { display: none; }
.inspector { position: sticky; top: 16px; max-height: calc(100vh - 32px); overflow-y: auto; background: var(--surface);
  border: 1px solid var(--line); border-radius: var(--r-lg); }
.inspector .close { position: absolute; top: 10px; right: 10px; z-index: 1; }
.insp-head { padding: 14px 48px 12px 16px; border-bottom: 1px solid var(--line); }
.insp-kicker { font-size: 12px; color: var(--text-3); }
.insp-head h2 { margin: 2px 0 6px; font-size: 16px; font-weight: 600; line-height: 1.35; }
.insp-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-bottom: 1px solid var(--line); }
.insp-stats > div { display: flex; flex-direction: column; padding: 10px 16px; }
.insp-stats > div + div { border-left: 1px solid var(--line); }
.insp-n { font-size: 18px; font-weight: 600; line-height: 1.35; }
.insp-sec { padding: 14px 16px; border-bottom: 1px solid var(--line); }
.insp-sec h3 { margin-bottom: 8px; font-size: 11.5px; font-weight: 600; letter-spacing: .05em; text-transform: uppercase; color: var(--text-3); }
.insp-sec .table-wrap { border: 1px solid var(--line); border-radius: var(--r); }
.insp-sec .about { margin-top: 10px; }
.stats-table th, .stats-table td { padding: 5px 8px; font-size: 12.5px; }
.stats-table th:first-child, .stats-table td:first-child { padding-left: 10px; }
.stats-table tbody th { min-width: 92px; }
.stats-table .mono { font-size: 11px; }
.stats-table .ci { display: block; margin-left: 0; font-size: 11px; }
.facts { display: grid; gap: 8px; }
.facts > div { display: grid; grid-template-columns: 128px minmax(0, 1fr); gap: 12px; }
.facts dt { font-size: 12px; color: var(--text-3); }
.examples { display: grid; gap: 8px; }
.example { display: block; padding: 8px 10px; color: inherit; border: 1px solid var(--line); border-radius: var(--r); }
.example:hover { border-color: var(--accent); text-decoration: none; }
.ex-head { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-3); }
.ex-head .chip { margin-left: auto; }
.ex-msg { display: block; margin-top: 2px; }
.example blockquote { margin-top: 6px; padding: 2px 0 2px 10px; font-size: 12.5px; color: var(--text-2); border-left: 2px solid var(--line-2); }
.example mark { color: inherit; background: var(--bad-tint); border-radius: 2px; }
.sec-foot { margin-top: 10px; }
.insp-foot { padding: 12px 16px; }
html:not(.js) .inspector[hidden], html:not(.js) .rule-detail[hidden] { display: block !important; }
html:not(.js) .inspector { position: static; max-height: none; }
html:not(.js) .inspector .close { display: none; }
html:not(.js) .rule-detail + .rule-detail { border-top: 4px solid var(--bg); }

/* tabs */
.tabs { display: flex; gap: 4px; margin-bottom: 16px; overflow-x: auto; border-bottom: 1px solid var(--line-2); }
.tab { display: inline-flex; align-items: center; gap: 6px; margin-bottom: -1px; padding: 8px 12px; font-size: 13px; font-weight: 500;
  color: var(--text-2); white-space: nowrap; background: none; border: 0; border-bottom: 2px solid transparent; cursor: pointer; }
.tab:hover { color: var(--text); }
.tab[aria-selected="true"] { color: var(--accent); border-bottom-color: var(--accent); }
.tab-n { padding: 0 6px; font-size: 11px; line-height: 16px; background: var(--hover); border-radius: 8px; }
.tab-n.warn { color: var(--warn); background: var(--warn-bg); }
html:not(.js) .tabs { display: none; }
html:not(.js) .tab-panel + .tab-panel { margin-top: 24px; }

/* detection */
.stepper { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); padding: 0; list-style: none; }
.stepper li { display: flex; gap: 10px; padding: 2px 16px 2px 0; }
.stepper li + li { padding-left: 16px; border-left: 1px solid var(--line); }
.step-n { display: grid; flex: none; place-items: center; width: 22px; height: 22px; font-size: 12px; font-weight: 600;
  color: var(--accent); background: var(--accent-bg); border-radius: 50%; }
.step-title { margin-bottom: 2px; font-weight: 600; }
.stepper p + p { font-size: 12.5px; color: var(--text-2); }

/* evidence sources */
.src-tag { display: inline-block; margin-left: 6px; padding: 0 5px; font-size: 10.5px; font-weight: 600; line-height: 16px;
  letter-spacing: .02em; color: var(--accent); background: var(--accent-bg); border: 1px solid #c6dcf3; border-radius: 4px;
  vertical-align: 1px; white-space: nowrap; cursor: help; }
.kpi-value .src-tag { margin-left: 8px; vertical-align: 4px; }
.src-note .src-tag { margin: 0 6px 0 0; }
.sources { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.source { min-width: 0; padding: 2px 24px 2px 0; }
.source + .source { padding: 2px 0 2px 24px; border-left: 1px solid var(--line); }
.source-kicker { font-size: 11px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: var(--text-3); }
.source-title { display: flex; align-items: center; gap: 6px; margin-top: 2px; font-size: 15px; font-weight: 600; }
.source-title .src-tag { margin-left: 0; }
.source-sub { margin-top: 2px; color: var(--text-2); }
.source.warn .source-title { color: var(--warn); }
.source.neutral .source-title { color: var(--text-3); }
.cmp { display: flex; gap: 2px; height: 8px; margin-top: 12px; overflow: hidden; border-radius: 3px; }
.cmp span { min-width: 2px; }
.cmp-dev { background: #0066cc; } .cmp-heldout { background: #5a9ee0; } .cmp-redteam { background: #a9cbee; }
.cmp-keys { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 6px; font-size: 12px; color: var(--text-2); }
.cmp-keys i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; }
.tile-label { margin-top: 12px; font-size: 12px; color: var(--text-3); }
.tiles { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; padding: 0; list-style: none; }
.tile { padding: 0 6px; font-size: 11px; line-height: 20px; border: 1px solid; border-radius: 4px; cursor: default; }
.tile.ok { color: var(--ok); background: var(--ok-bg); border-color: var(--ok-line); }
.tile.bad { color: var(--bad); background: var(--bad-bg); border-color: var(--bad-line); }
.source-foot { margin-top: 12px; }
.src-note { margin: -4px 0 12px; font-size: 12.5px; color: var(--text-2); }
.src-note .go { margin-left: 4px; }
.live-row th, .live-row td { background: var(--surface-2); }

/* charts (inline SVG) */
svg.chart { display: block; width: 100%; height: auto; font-family: var(--sans); }
.chart .grid { stroke: #efeff2; }
.chart .axis { stroke: #c7c7cc; }
.chart text { font-size: 11px; }
.chart .tick, .chart .note { fill: var(--text-3); }
.chart .label { fill: var(--text-2); }
.chart .note.strong { fill: var(--text); font-weight: 600; }
.chart .guide { stroke: var(--bad); stroke-dasharray: 4 3; }
.chart .line { fill: none; stroke-width: 1.75; stroke-linejoin: round; }
.chart .line.s1 { stroke: var(--s1); } .chart .line.s2 { stroke: var(--s2); }
.chart .line.ref { stroke: #aeaeb2; stroke-width: 1; stroke-dasharray: 4 4; }
.chart .dot.s1 { fill: var(--s1); } .chart .dot.s2 { fill: var(--s2); }
.chart .mark { fill: none; stroke-width: 2; }
.chart .mark.s1 { stroke: var(--s1); } .chart .mark.s2 { stroke: var(--s2); } .chart .mark.bad { stroke: var(--bad); }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--text-2); }
.swatch { display: inline-block; width: 9px; height: 9px; margin-right: 6px; vertical-align: -1px; border-radius: 50%; }
.swatch.s1 { background: var(--s1); } .swatch.s2 { background: var(--s2); }
.swatch.ring { border: 2px solid var(--s2); } .swatch.ring1 { border: 2px solid var(--s1); } .swatch.bad { border: 2px solid var(--bad); }
.swatch.ref { width: 14px; height: 0; border-top: 1px dashed #8e8e93; border-radius: 0; }

/* calls workspace */
.calls-toolbar .search { max-width: 360px; }
.workspace { display: grid; grid-template-columns: 300px minmax(0, 1fr) 360px; height: max(560px, calc(100vh - 196px));
  overflow: hidden; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); }
.pane { display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; }
.list-pane { border-right: 1px solid var(--line); }
.context-pane { background: var(--surface-2); border-left: 1px solid var(--line); }
.pane-head { display: flex; flex: none; align-items: center; justify-content: space-between; gap: 8px; min-height: 41px;
  padding: 8px 14px; border-bottom: 1px solid var(--line); }
.pane-title { font-weight: 600; }
.pane-meta { font-size: 12px; color: var(--text-3); }
.pane-foot { flex: none; padding: 7px 14px; font-size: 11.5px; color: var(--text-3); border-top: 1px solid var(--line); }
.call-list { flex: 1; overflow-y: auto; outline-offset: -2px; }
.call-row { display: block; width: 100%; padding: 9px 14px 9px 11px; text-align: left; background: none; border: 0;
  border-bottom: 1px solid var(--line); border-left: 3px solid transparent; cursor: pointer; }
.call-row:hover { background: var(--surface-2); }
.call-row[aria-selected="true"] { background: var(--accent-bg); border-left-color: var(--accent); }
.row-top { display: flex; align-items: center; gap: 8px; }
.row-id { font-size: 12.5px; font-weight: 500; }
.row-time { margin-left: auto; font-size: 11.5px; color: var(--text-3); font-variant-numeric: tabular-nums; white-space: nowrap; }
.row-line { display: flex; align-items: center; gap: 8px; margin-top: 2px; padding-left: 16px; font-size: 12.5px; color: var(--text-2); }
.row-sum { flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.row-n { flex: none; padding: 0 6px; font-size: 11px; font-weight: 600; line-height: 16px; color: var(--text-2); background: var(--hover); border-radius: 8px; }
.row-n.bad { color: var(--bad); background: var(--bad-bg); } .row-n.warn { color: var(--warn); background: var(--warn-bg); }
.more-btn { display: block; width: 100%; padding: 10px; color: var(--accent); background: none; border: 0; cursor: pointer; }
.list-empty { padding: 28px 14px; text-align: center; color: var(--text-3); }
.t-head { flex: none; padding: 12px 18px 12px; border-bottom: 1px solid var(--line); }
.t-title { display: flex; align-items: center; gap: 10px; }
.t-title h2 { font: 600 15px/1.3 var(--mono); }
.t-nav { display: flex; gap: 4px; margin-left: auto; }
.t-nav button { width: 28px; height: 26px; padding: 0; color: var(--text-2); background: var(--surface); border: 1px solid var(--line-2);
  border-radius: var(--r); cursor: pointer; }
.t-nav button:hover { background: var(--hover); }
.t-nav button:disabled { opacity: .4; cursor: default; }
.kv { display: flex; flex-wrap: wrap; gap: 2px 20px; margin-top: 8px; font-size: 12px; }
.kv > div { display: flex; gap: 6px; }
.kv dt { color: var(--text-3); }
.kv dd { color: var(--text); font-variant-numeric: tabular-nums; }
.t-warn { margin-top: 8px; padding: 6px 10px; font-size: 12px; color: var(--warn); background: var(--warn-bg);
  border: 1px solid var(--warn-line); border-radius: var(--r); }
.cstrip { display: grid; grid-template-columns: 58px minmax(0, 1fr); gap: 0 8px; margin-top: 14px; }
.cs-names { display: grid; grid-template-rows: 10px 10px; row-gap: 5px; font-size: 11px; line-height: 10px; color: var(--text-3); }
.cs-plot { position: relative; display: grid; grid-template-rows: 10px 10px auto; row-gap: 5px; }
.cs-lane { position: relative; background: #f3f3f5; border-radius: 2px; }
.cs-seg { position: absolute; top: 0; bottom: 0; min-width: 3px; padding: 0; border: 0; border-radius: 2px; cursor: pointer; }
.cs-lane.agent .cs-seg { background: #9cc3ea; }
.cs-lane.customer .cs-seg { background: #c4c4cb; }
.cs-lane .cs-seg.v { background: var(--bad); }
.cs-lane .cs-seg.u { background: var(--warn-fill); }
.cs-seg.stop::after { content: ""; position: absolute; top: -7px; left: 50%; width: 5px; height: 5px; margin-left: -2.5px;
  background: #0b2545; transform: rotate(45deg); }
.cs-seg:hover { box-shadow: 0 0 0 1px var(--text-3); }
.cs-seg.cur { z-index: 1; box-shadow: 0 0 0 2px var(--accent); }
.cstrip.replaying .cs-seg.ahead { opacity: .25; }
.cs-head { position: absolute; top: -3px; height: 31px; width: 2px; margin-left: -1px; background: var(--text); border-radius: 1px;
  pointer-events: none; transition: left .3s ease; }
.cs-axis { display: flex; justify-content: space-between; font-size: 11px; color: var(--text-3); font-variant-numeric: tabular-nums; }
.tl-legend { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 6px; font-size: 11.5px; color: var(--text-3); }
.tl-legend .key i { display: inline-block; width: 10px; height: 8px; border-radius: 2px; background: var(--track); }
.tl-legend .key i.agent { background: #9cc3ea; } .tl-legend .key i.customer { background: #c4c4cb; }
.tl-legend .key i.v { background: var(--bad); } .tl-legend .key i.u { background: var(--warn-fill); }
.tl-legend .key i.stop { width: 6px; height: 6px; margin: 0 2px; background: #0b2545; border-radius: 0; transform: rotate(45deg); }
.replay { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; margin-top: 12px; }
.rp-play { display: inline-flex; align-items: center; gap: 7px; height: 28px; padding: 0 12px 0 11px; font-size: 12.5px; font-weight: 600;
  color: var(--accent); background: var(--accent-bg); border: 0; border-radius: 14px; cursor: pointer; }
.rp-play:hover { background: #dbe9f9; }
.rp-play .ic { width: 0; height: 0; border-top: 5px solid transparent; border-bottom: 5px solid transparent; border-left: 8px solid currentColor; }
.rp-play .ic.pause { width: 8px; height: 10px; border: 0; border-left: 3px solid currentColor; border-right: 3px solid currentColor; }
.rp-step { width: 28px; height: 28px; padding: 0; font-size: 15px; line-height: 1; color: var(--text-2); background: var(--surface);
  border: 1px solid var(--line-2); border-radius: 14px; cursor: pointer; }
.rp-step:hover { background: var(--hover); }
.rp-step:disabled { opacity: .4; cursor: default; }
.replay .text-btn { margin-left: auto; }
.rp-pos { font-size: 12px; color: var(--text-3); font-variant-numeric: tabular-nums; }
.shield { flex: none; width: 13px; height: 13px; fill: #0b2545; }
.t-body { position: relative; flex: 1; overflow-y: auto; padding: 6px 0 28px; }
.turns { padding: 0; list-style: none; }
.turns.chat { display: flex; flex-direction: column; padding: 0 18px; }
.turn { display: flex; flex-direction: column; align-items: flex-start; max-width: min(78%, 580px); margin-top: 12px; }
.turn.agent { align-self: flex-end; align-items: flex-end; }
.b-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 8px; margin: 0 6px 3px; font-size: 11.5px; color: var(--text-3); }
.turn.agent .b-meta { justify-content: flex-end; }
.who-name { font-weight: 600; color: var(--text-2); }
.who-time { font-variant-numeric: tabular-nums; }
.b-tag { padding: 0 5px; font: 600 10.5px/16px var(--mono); border: 0; border-radius: 4px; cursor: pointer; }
.b-tag.v { color: var(--bad); background: var(--bad-bg); } .b-tag.u { color: var(--warn); background: var(--warn-bg); }
.b-tag:hover { box-shadow: 0 0 0 1px currentColor; }
.bubble { padding: 8px 12px; line-height: 1.55; overflow-wrap: anywhere; background: #f0f0f3; border-radius: 14px 14px 14px 4px; }
.turn.agent .bubble { background: #e6f0fa; border-radius: 14px 14px 4px 14px; }
.turn.flag-v .bubble { box-shadow: inset 0 0 0 1.5px var(--bad); }
.turn.flag-u .bubble { box-shadow: inset 0 0 0 1.5px var(--warn-fill); }
.turn.pulse .bubble, .turn.hit .g-note { animation: ring 1.4s ease-out; }
@keyframes ring { from { box-shadow: 0 0 0 4px rgba(0, 102, 204, .35); } }
.turn-text mark { padding: 1px 0; color: inherit; border-radius: 2px; cursor: pointer; }
mark.v { background: var(--bad-tint); box-shadow: inset 0 -1.5px 0 var(--bad); }
mark.u { background: var(--warn-tint); box-shadow: inset 0 -1.5px 0 var(--warn-fill); }
.asr-low { display: inline-block; padding: 0 5px; font-size: 11px; color: var(--warn); background: var(--warn-bg); border-radius: 4px; }
.g-note { max-width: 100%; margin-top: 5px; padding: 7px 10px; font-size: 12px; line-height: 1.45; color: var(--text-2);
  background: #f1f4f8; border: 1px solid #d9e0ea; border-radius: 10px; }
.g-head { display: flex; align-items: center; gap: 6px; }
.g-head strong { font-weight: 600; color: #0b2545; }
.g-rule { margin-left: auto; padding-left: 8px; font: 500 11px var(--mono); color: var(--text-3); }
.g-why { margin-top: 2px; }
.g-say { margin-top: 3px; }
.g-say-l { margin-right: 6px; font-weight: 600; }
.event { align-self: center; max-width: 92%; margin-top: 12px; padding: 2px 10px; font: 11px/1.6 var(--mono); color: var(--text-3);
  text-align: center; background: var(--surface-2); border: 1px solid var(--line); border-radius: 10px; }
.ev-t { margin-right: 8px; }
.t-body.replaying .ahead { display: none; }
.t-body.replaying .now { animation: rise .3s ease-out; }
@keyframes rise { from { opacity: 0; transform: translateY(6px); } }
.f-sum { display: flex; gap: 10px; }
.f-scroll { flex: 1; overflow-y: auto; padding: 12px; }
.f-group + .f-group { margin-top: 16px; }
.f-group-title { display: flex; align-items: center; gap: 6px; margin: 0 2px 6px; font-size: 11.5px; font-weight: 600;
  letter-spacing: .05em; text-transform: uppercase; color: var(--text-3); }
.finding { padding: 10px 12px; background: var(--surface); border: 1px solid var(--line); border-left: 3px solid var(--line-2);
  border-radius: var(--r); cursor: pointer; }
.finding + .finding { margin-top: 8px; }
.finding.v { border-left-color: var(--bad); } .finding.u { border-left-color: var(--warn-fill); }
.finding:hover { box-shadow: 0 1px 4px rgba(0, 0, 0, .08); }
.finding.active { box-shadow: 0 0 0 2px var(--accent); }
.f-title { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; line-height: 1.35; }
.f-id { margin-left: auto; font: 500 11.5px var(--mono); color: var(--text-3); }
.f-meta { margin-top: 2px; font-size: 11.5px; color: var(--text-3); }
.f-msg { margin-top: 6px; }
.f-ev { display: flex; align-items: baseline; gap: 8px; margin-top: 6px; font-size: 12.5px; color: var(--text-2); }
.f-ev q { overflow-wrap: anywhere; }
.f-guard { display: flex; align-items: flex-start; gap: 6px; margin-top: 6px; font-size: 12.5px; color: #0b2545; }
.f-guard .shield { margin-top: 2px; }
.jump { flex: none; padding: 1px 6px; font-size: 11.5px; font-weight: 600; color: var(--accent); background: var(--accent-bg);
  border: 0; border-radius: 4px; cursor: pointer; }
.jump:hover { background: #dbe9f9; }
.f-next { display: flex; gap: 8px; margin-top: 8px; font-size: 12.5px; color: var(--text-2); }
.f-next-l { flex: none; font-size: 11px; font-weight: 600; line-height: 18px; letter-spacing: .04em; text-transform: uppercase;
  color: var(--text-3); }
.f-more { margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--line); }
.f-more + .f-more { margin-top: 0; }
.f-more > summary { color: var(--text-2); font-size: 12.5px; }
.f-body { display: grid; gap: 8px; margin: 8px 0 2px; font-size: 12.5px; }
.f-body dt { font-size: 11.5px; color: var(--text-3); }
.f-body code { font-size: 11.5px; word-break: break-word; color: var(--text-2); }
.flow { display: flex; gap: 0; margin: 2px 0 0; padding: 0; list-style: none; font-size: 11.5px; }
.flow li { position: relative; padding: 1px 8px 1px 14px; color: var(--text-3); background: var(--hover); }
.flow li:first-child { padding-left: 8px; border-radius: 4px 0 0 4px; }
.flow li:last-child { border-radius: 0 4px 4px 0; }
.flow li + li::before { content: ""; position: absolute; top: 50%; left: 3px; width: 5px; height: 5px; margin-top: -3px;
  border-top: 1.5px solid var(--text-3); border-right: 1.5px solid var(--text-3); transform: rotate(45deg); }
.flow li.on { font-weight: 600; color: var(--accent); background: var(--accent-bg); }
.gauge { margin: 26px 0 0; }
.g-track { position: relative; height: 10px; background: var(--track); border-radius: 3px; }
.g-zone { position: absolute; top: 0; bottom: 0; }
.g-clear { background: var(--ok-line); border-radius: 3px 0 0 3px; }
.g-review { background: var(--warn-tint); }
.g-fail { background: var(--bad-tint); border-radius: 0 3px 3px 0; }
.g-mark { position: absolute; top: -4px; bottom: -4px; width: 2px; margin-left: -1px; background: var(--text); border-radius: 1px; }
.g-val { position: absolute; bottom: 100%; left: 50%; margin-bottom: 2px; padding: 0 4px; font: 600 11px/16px var(--mono);
  color: #fff; background: var(--text); border-radius: 3px; transform: translateX(-50%); white-space: nowrap; }
.g-scale { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 10px; margin-top: 6px; font-size: 11px;
  color: var(--text-3); }
.g-key { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.g-key i { position: static; display: inline-block; width: 8px; height: 8px; border-radius: 2px; }
.band-mini { display: block; width: 140px; height: 8px; }
.panel-actions .g-scale { margin-top: 0; gap: 12px; }
.g-cap { margin-top: 4px; font-size: 11.5px; line-height: 1.45; color: var(--text-3); }

/* tooltip */
.tip { position: fixed; z-index: 50; display: flex; flex-direction: column; gap: 2px; max-width: 320px; padding: 8px 10px;
  font-size: 12px; line-height: 1.45; color: #e8e8ed; background: #1d1d1f; border-radius: var(--r);
  box-shadow: 0 6px 20px rgba(0, 0, 0, .18); pointer-events: none; }
.tip strong { font-weight: 600; color: #fff; }
.tip span + strong { margin-top: 4px; }

/* responsive */
@media (max-width: 1320px) {
  .workspace { grid-template-columns: 264px minmax(0, 1fr) 320px; }
}
@media (max-width: 1200px) {
  .grid-main { grid-template-columns: minmax(0, 1fr); }
  .split-view.open { grid-template-columns: minmax(0, 1fr); }
  .inspector { position: fixed; top: 0; right: 0; bottom: 0; z-index: 30; width: min(500px, 100%); max-height: none;
    border-radius: 0; border-width: 0 0 0 1px; box-shadow: -12px 0 32px rgba(0, 0, 0, .14); }
  .split-view.open .hide-sm { display: table-cell; }
}
@media (max-width: 1100px) {
  .kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .charts { grid-template-columns: minmax(0, 1fr); }
  .workspace { grid-template-columns: 248px minmax(0, 1fr); height: auto; }
  .list-pane, .transcript-pane { height: max(480px, calc(100vh - 220px)); }
  .context-pane { grid-column: 1 / -1; border-top: 1px solid var(--line); border-left: 0; }
  .f-scroll { overflow: visible; }
}
@media (max-width: 960px) {
  .app { grid-template-columns: minmax(0, 1fr); }
  .side { z-index: 20; flex-direction: row; align-items: center; gap: 10px; height: auto; padding: 8px 12px; overflow-x: auto;
    border-right: 0; border-bottom: 1px solid var(--line); }
  .ctx, .side-foot { display: none; }
  .brand { padding: 4px; }
  .nav { flex-direction: row; }
  .nav a { padding: 6px 10px; white-space: nowrap; }
  .nav-ico { display: none; }
  .side-health { margin-left: auto; white-space: nowrap; }
  .main { padding: 18px 16px 40px; }
  .page-head { flex-direction: column; align-items: stretch; gap: 12px; }
  .inspector { top: 0; }
}
@media (max-width: 720px) {
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .kpi-verdicts { grid-column: 1 / -1; }
  .vstat { padding-right: 8px; padding-left: 12px; }
  .vstat .kpi-label { white-space: nowrap; }
  .vstat-p { display: block; margin-left: 0; font-size: 12px; line-height: 1.2; }
  .vbar { margin-right: 12px; margin-left: 12px; }
  .kpi-value { font-size: 20px; }
  .nav-n { display: none; }
  .side-health { gap: 0; padding: 8px; font-size: 0; }
  .search, .calls-toolbar .search { flex-basis: 100%; max-width: none; }
  .toolbar-count { margin-left: 0; }
  .hide-sm, .split-view.open .hide-sm { display: none; }
  .rules-table td:first-child { min-width: 128px; }
  .calls-cell .meter, .cov-cell .meter { display: none; }
  .rules-table .chip { gap: 0; font-size: 0; }
  .rules-table th, .rules-table td { padding-right: 8px; padding-left: 8px; }
  .issue-head, .checks-head { display: none; }
  .db-head .db-scale, .db-head span:nth-child(4), .db-row .db-z { display: none; }
  .db-head, .db-row { grid-template-columns: minmax(0, 1fr) 88px; gap: 4px 12px; }
  .db-head span:nth-child(5), .db-row .db-after { display: none; }
  .db-track { grid-column: 1 / -1; grid-row: 2; }
  .issue { grid-template-columns: minmax(0, 1fr) auto 10px; }
  .is-kind { grid-column: 1 / -1; }
  .is-spark { display: none; }
  .check-row > summary { grid-template-columns: minmax(0, 1fr) auto 10px; }
  .cr-status { grid-column: 1 / -1; }
  .cr-detail { padding-left: 16px; }
  .stepper { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .stepper li + li { padding: 10px 0 0; border-top: 1px solid var(--line); border-left: 0; }
  .sources { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .source, .source + .source { padding: 0; border-left: 0; }
  .source + .source { padding-top: 14px; border-top: 1px solid var(--line); }
  .facts > div { grid-template-columns: minmax(0, 1fr); gap: 0; }
  .workspace { grid-template-columns: minmax(0, 1fr); }
  .list-pane { height: 300px; border-right: 0; border-bottom: 1px solid var(--line); }
  .transcript-pane { height: 75vh; }
  .turns.chat { padding: 0 12px; }
  .turn { max-width: 92%; }
  .cstrip { grid-template-columns: 50px minmax(0, 1fr); }
  .ph-stats { flex-wrap: wrap; }
  .pane-foot, .search kbd { display: none; }
  .search input { padding-right: 10px; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; }
}
@media print {
  .side, .toolbar, .tabs, .t-nav { display: none !important; }
  .app { display: block; }
  .js .page { display: block; }
  .tab-panel[hidden] { display: block !important; }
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
  function dot(kind) { var d = el("span", "dot " + kind); d.setAttribute("aria-hidden", "true"); return d; }
  function scrollWithin(box, node, center) {
    // scroll a pane, never the page, so the item is in view
    var top = node.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop;
    var target = center ? top - box.clientHeight / 2 + node.offsetHeight / 2 : null;
    if (!center) {
      if (top < box.scrollTop) target = top - 8;
      else if (top + node.offsetHeight > box.scrollTop + box.clientHeight) target = top + node.offsetHeight - box.clientHeight + 8;
      else return;
    }
    box.scrollTo({ top: Math.max(0, target), behavior: reduced ? "auto" : "smooth" });
  }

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
  var tabsets = {};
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
    if (tabsets[target.name]) tabsets[target.name](target.params.get("tab"));
    if (handlers[target.name]) handlers[target.name](target.params);
  }
  window.addEventListener("hashchange", route);

  // ---- tabs: one panel at a time, the choice kept in the URL ---------------------------
  $$(".tabset").forEach(function (set) {
    var page = set.closest(".page").dataset.page;
    var tabs = $$('[role="tab"]', set);
    var panels = $$('[role="tabpanel"]', set);
    function show(key, focus) {
      if (!tabs.some(function (t) { return t.dataset.tab === key; })) return false;
      tabs.forEach(function (t) {
        var on = t.dataset.tab === key;
        t.setAttribute("aria-selected", String(on));
        t.tabIndex = on ? 0 : -1;
        if (on && focus) t.focus();
      });
      panels.forEach(function (p) { p.hidden = p.dataset.tab !== key; });
      return true;
    }
    function choose(key, focus) {
      if (show(key, focus)) history.replaceState(null, "", "#" + page + "?tab=" + key);
    }
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { choose(t.dataset.tab); });
      t.addEventListener("keydown", function (e) {
        var next = null;
        if (e.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
        else if (e.key === "ArrowLeft") next = tabs[(i - 1 + tabs.length) % tabs.length];
        else if (e.key === "Home") next = tabs[0];
        else if (e.key === "End") next = tabs[tabs.length - 1];
        if (next) { e.preventDefault(); choose(next.dataset.tab, true); }
      });
    });
    show(tabs[0].dataset.tab);
    tabsets[page] = function (key) { if (key) show(key); };
  });

  // ---- rules: filter, sort, inspect ----------------------------------------------------
  (function () {
    var table = $("#rule-table");
    if (!table) return;
    var tbody = $("tbody", table);
    var rows = $$("tr.rule-row", table);
    var view = $("#rule-view"), panel = $("#rule-panel"), closer = $("#rule-close");
    var details = $$(".rule-detail", panel);
    var search = $("#rule-search"), severity = $("#rule-severity"), layer = $("#rule-layer");
    var active = $("#rule-active"), count = $("#rule-count"), empty = $("#rules-empty");
    var seg = $("#rule-split");
    var split = "all", sortKey = null, sortDir = 1, openId = null;
    var FIRST = { rule: 1, severity: 1, calls: -1, review: -1, coverage: 1, precision: 1 };

    function visible() { return rows.filter(function (r) { return !r.hidden; }); }
    function filter() {
      var q = search.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var ok = (!q || row.dataset.rule.toLowerCase().indexOf(q) !== -1 || row.dataset.title.indexOf(q) !== -1)
          && (!severity.value || row.dataset.severity === severity.value)
          && (!layer.value || row.dataset.layer === layer.value)
          && (!active.checked || row.dataset.active === "1");
        row.hidden = !ok;
        if (ok) shown += 1;
      });
      count.textContent = shown + " of " + rows.length + " rules";
      empty.hidden = shown !== 0;
    }
    var typing = null;
    search.addEventListener("input", function () { clearTimeout(typing); typing = setTimeout(filter, 80); });
    [severity, layer, active].forEach(function (c) { c.addEventListener("change", filter); });

    function value(row, key) {
      if (key === "rule") return row.dataset.rule;
      if (key === "severity") return Number(row.dataset.sev);
      if (key === "calls") return Number(row.dataset.calls);
      if (key === "review") return Number(row.dataset.review);
      var cell = $((key === "coverage" ? ".cov-cell" : ".prec-cell") + ' .by-split[data-split="' + split + '"]', row);
      return cell ? Number(cell.dataset.v) : -1;
    }
    function sortRows() {
      if (!sortKey) return;
      var metric = sortKey === "coverage" || sortKey === "precision";
      rows.slice().sort(function (a, b) {
        var x = value(a, sortKey), y = value(b, sortKey);
        if (metric && (x < 0 || y < 0) && x !== y) return x < 0 ? 1 : -1;  // no value: always last
        var c = typeof x === "string" ? x.localeCompare(y, undefined, { numeric: true }) : x - y;
        return c * sortDir || Number(a.dataset.order) - Number(b.dataset.order);
      }).forEach(function (row) { tbody.appendChild(row); });
      $$("th[aria-sort]", table).forEach(function (th) {
        var key = $(".sort", th).dataset.sort;
        th.setAttribute("aria-sort", key === sortKey ? (sortDir > 0 ? "ascending" : "descending") : "none");
      });
    }
    $$(".sort", table).forEach(function (button) {
      button.addEventListener("click", function () {
        var key = button.dataset.sort;
        sortDir = key === sortKey ? -sortDir : FIRST[key];
        sortKey = key;
        sortRows();
      });
    });
    function setSplit(value) {
      split = value;
      $$(".by-split", table).forEach(function (s) { s.hidden = s.dataset.split !== value; });
      if (seg) $$("button", seg).forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.split === value)); });
      if (sortKey === "coverage" || sortKey === "precision") sortRows();
    }
    if (seg) seg.addEventListener("click", function (event) {
      var button = event.target.closest("button");
      if (button) setSplit(button.dataset.split);
    });

    function open(id) {
      var detail = details.filter(function (d) { return d.dataset.rule === id; })[0];
      if (!detail) return false;
      details.forEach(function (d) { d.hidden = d !== detail; });
      panel.hidden = false;
      view.classList.add("open");
      rows.forEach(function (r) { r.classList.toggle("is-selected", r.dataset.rule === id); });
      openId = id;
      panel.scrollTop = 0;
      return true;
    }
    function hide() {
      panel.hidden = true;
      view.classList.remove("open");
      rows.forEach(function (r) { r.classList.remove("is-selected"); });
      openId = null;
    }
    function close() {
      var id = openId;
      hide();
      history.replaceState(null, "", "#rules");
      var row = rows.filter(function (r) { return r.dataset.rule === id; })[0];
      if (row) row.focus();
    }
    function choose(row) {
      if (open(row.dataset.rule)) history.replaceState(null, "", "#rules?rule=" + encodeURIComponent(row.dataset.rule));
    }
    rows.forEach(function (row) {
      row.addEventListener("click", function (e) { if (!e.target.closest("a")) choose(row); });
      row.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(row); return; }
        if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
        e.preventDefault();
        var list = visible(), at = list.indexOf(row);
        var next = list[e.key === "ArrowDown" ? Math.min(list.length - 1, at + 1) : Math.max(0, at - 1)];
        if (next) next.focus();
      });
    });
    closer.addEventListener("click", close);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && current === "rules" && openId) close();
    });
    setSplit("all");
    filter();
    handlers.rules = function (params) {
      var id = params.get("rule");
      var row = rows.filter(function (r) { return r.dataset.rule === id; })[0];
      if (!row) { if (openId) hide(); return; }
      row.hidden = false;
      open(id);
      row.scrollIntoView({ block: "nearest" });
    };
  })();

  // ---- calls -------------------------------------------------------------------------
  (function () {
    var source = $("#calls-data");
    if (!source) return;
    var data = JSON.parse(source.textContent);
    var calls = data.calls, RULES = data.rules, POLICY = data.policy || "";
    var list = $("#call-list"), detail = $("#call-detail"), side = $("#call-findings");
    var count = $("#call-count"), clear = $("#f-clear"), search = $("#f-search");
    var seg = $("#f-verdict"), ruleSel = $("#f-rule"), sevSel = $("#f-severity");
    var verSel = $("#f-version");
    var PAGE = 300;
    var VERDICT = { FAIL: ["fail", "bad", "Failed"], ESCALATE: ["review", "warn", "Needs review"],
                    PASS: ["pass", "ok", "Passed"] };
    var TIER = { exact: "exact rule", T1: "cue words", T2: "classifier", T3: "review band",
                 ingest: "input check" };
    var RANK = { critical: 0, major: 1, minor: 2 };
    var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var state = { verdict: "", rule: "", severity: "", version: "", q: "" };
    var shown = [], limit = PAGE, selected = null, selectedTurn = null;
    var tBody = null, fScroll = null, stripEl = null, playhead = null;
    var play = { on: false, running: false, at: -1, items: [], timer: null, ui: null };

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
    function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }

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
    function ordered(findings) {
      return findings.slice().sort(function (a, b) {
        return (a.o === "violation" ? 0 : 1) - (b.o === "violation" ? 0 : 1)
          || RANK[a.s] - RANK[b.s] || ((a.i === null ? -1 : a.i) - (b.i === null ? -1 : b.i));
      });
    }
    function writeHash() {
      var params = new URLSearchParams();
      Object.keys(state).forEach(function (k) { if (state[k]) params.set(k, state[k]); });
      if (selected) params.set("call", selected.id);
      if (selected && selectedTurn !== null) params.set("turn", String(selectedTurn));
      var qs = params.toString();
      history.replaceState(null, "", "#calls" + (qs ? "?" + qs : ""));
    }
    function syncControls() {
      $$("button", seg).forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.v === state.verdict)); });
      ruleSel.value = state.rule; sevSel.value = state.severity; verSel.value = state.version;
      if (search.value !== state.q) search.value = state.q;
      clear.hidden = !(state.verdict || state.rule || state.severity || state.version || state.q);
    }

    // list
    function renderList() {
      shown = calls.filter(matches);
      var fragment = document.createDocumentFragment();
      shown.slice(0, limit).forEach(function (c) {
        var row = el("button", "call-row");
        row.type = "button";
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", String(c === selected));
        row.dataset.id = c.id;
        var top = el("span", "row-top");
        var verdict = dot(VERDICT[c.v][0]);
        verdict.setAttribute("aria-hidden", "false");
        verdict.setAttribute("role", "img");
        verdict.setAttribute("aria-label", VERDICT[c.v][2]);
        top.append(verdict, el("span", "mono row-id", c.id), el("span", "row-time", when(c.t)));
        var line = el("span", "row-line");
        if (c.f.length) {
          var worst = ordered(c.f)[0];
          line.append(el("span", "row-sum", title(worst.r)));
          var rules = new Set(c.f.map(function (f) { return f.r; })).size;
          var badge = el("span", "row-n " + VERDICT[c.v][1], String(rules));
          badge.title = plural(rules, "rule", "rules") + " with findings";
          line.append(badge);
        } else {
          line.append(el("span", "row-sum muted", "No findings"));
        }
        row.append(top, line);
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
      var total = calls.length < data.total ? " of " + calls.length.toLocaleString() + " here" : "";
      count.textContent = shown.length.toLocaleString() + (shown.length === 1 ? " call" : " calls") + total;
    }
    function markRows() {
      $$(".call-row", list).forEach(function (row) {
        row.setAttribute("aria-selected", String(Boolean(selected) && row.dataset.id === selected.id));
      });
    }

    // transcript
    function findingAt(c, turn, rule) {
      return c.f.filter(function (f) { return f.i === turn && (!rule || f.r === rule); });
    }
    function navButton(label, symbol, delta) {
      var b = el("button", "", symbol);
      b.type = "button";
      b.setAttribute("aria-label", label);
      b.title = label;
      var index = shown.indexOf(selected);
      b.disabled = index === -1 || index + delta < 0 || index + delta >= shown.length;
      b.addEventListener("click", function () { step(delta); });
      return b;
    }
    // transcript: the call as a conversation (customer left, agent right) under a strip of
    // who spoke when; a replay steps through it and stops where the inline guard steps in
    // a constant icon (never data), parsed as HTML so it needs no namespace URL
    var SHIELD = '<svg class="shield" viewBox="0 0 16 16" aria-hidden="true">'
      + '<path d="M8 1.5l5.5 2.1v4c0 3.2-2.2 5.9-5.5 7-3.3-1.1-5.5-3.8-5.5-7v-4z"/></svg>';
    function shield() {
      var wrap = el("span");
      wrap.innerHTML = SHIELD;
      return wrap.firstChild;
    }
    function stopAt(c, turn) {
      return (c.g || []).filter(function (s) { return s.i === turn; })[0] || null;
    }
    function spansOf(c) {
      // each turn's place on the call's clock, as fractions of the call; turn order if untimed
      var timed = c.turns.length > 0 && c.turns.every(function (t) { return t.ts !== null; });
      var raw = c.turns.map(function (t, k) {
        if (!timed) return [k, k + 1];
        var next = c.turns[k + 1];
        var end = t.te !== null && t.te > t.ts ? t.te : next && next.ts > t.ts ? next.ts : t.ts + 1;
        return [t.ts, end];
      });
      var total = raw.reduce(function (m, s) { return Math.max(m, s[1]); }, 0);
      if (timed && c.d !== null && c.d > total) total = c.d;
      total = total || 1;
      return { timed: timed, total: total, at: raw.map(function (s) { return [s[0] / total, s[1] / total]; }) };
    }
    function callStrip(c, spans) {
      var box = el("div", "cstrip");
      var names = el("div", "cs-names");
      names.setAttribute("aria-hidden", "true");
      names.append(el("span", "", "Agent"), el("span", "", "Customer"));
      var plot = el("div", "cs-plot");
      plot.setAttribute("role", "group");
      plot.setAttribute("aria-label", "Who spoke when; flagged turns can be opened");
      var lanes = { A: el("div", "cs-lane agent"), C: el("div", "cs-lane customer") };
      plot.append(lanes.A, lanes.C);
      c.turns.forEach(function (t, k) {
        var at = spans.at[k], stop = stopAt(c, t.i);
        var b = el("button", "cs-seg" + (t.flag ? " " + t.flag : "") + (stop ? " stop" : ""));
        b.type = "button";
        b.dataset.turn = String(t.i);
        b.style.left = at[0] * 100 + "%";
        b.style.width = (at[1] - at[0]) * 100 + "%";
        var flag = t.flag === "v" ? "violation" : t.flag === "u" ? "needs review" : "";
        b.title = (t.sp === "A" ? "Agent" : "Customer") + ", turn " + t.i + (spans.timed ? " at " + clock(t.ts) : "")
          + (flag ? " · " + flag : "") + (stop ? " · the guard would stop it" : "");
        b.setAttribute("aria-label", b.title);
        if (!t.flag && !stop) b.tabIndex = -1;
        b.addEventListener("click", function () { if (play.on) seek(t.i); else goTurn(t.i); });
        lanes[t.sp].append(b);
      });
      playhead = el("span", "cs-head");
      playhead.hidden = true;
      var axis = el("div", "cs-axis");
      axis.setAttribute("aria-hidden", "true");
      axis.append(el("span", "", spans.timed ? "0:00" : "Start"), el("span", "", spans.timed ? clock(spans.total) : "End"));
      plot.append(playhead, axis);
      box.append(names, plot);
      var keys = el("div", "tl-legend");
      var legend = [["agent", "agent"], ["customer", "customer"], ["v", "violation"], ["u", "needs review"]];
      if (c.g) {
        // every agent line was replayed through the inline guard, as if about to be spoken
        var lines = c.turns.filter(function (t) { return t.sp === "A"; }).length;
        legend.push(["stop", "guard would stop " + (c.g.length || "none") + " of " + plural(lines, "agent line", "agent lines")]);
      }
      legend.forEach(function (k) {
        var key = el("span", "key");
        key.append(el("i", k[0]), document.createTextNode(k[1]));
        if (k[0] === "stop") key.title = "Each agent line was checked by the inline guard as if it were about to be spoken";
        keys.append(key);
      });
      stripEl = box;
      return [box, keys];
    }
    function turnNode(c, t) {
      var li = el("li", "turn " + (t.sp === "A" ? "agent" : "customer") + (t.flag ? " flag-" + t.flag : ""));
      li.dataset.turn = String(t.i);
      var meta = el("div", "b-meta");
      meta.append(el("span", "who-name", t.sp === "A" ? "Agent" : "Customer"));
      var time = el("span", "who-time", t.ts !== null ? clock(t.ts) + " · #" + t.i : "#" + t.i);
      if (t.asr !== null) time.title = "Speech recognition confidence " + t.asr.toFixed(2);
      meta.append(time);
      if (t.asr !== null && t.asr < data.asr_trust) meta.append(el("span", "asr-low", "low ASR " + t.asr.toFixed(2)));
      // the rules flagged on this turn, each opening its finding
      var flagged = [];
      findingAt(c, t.i).forEach(function (f) { if (flagged.indexOf(f.r) === -1) flagged.push(f.r); });
      flagged.forEach(function (r) {
        var hits = findingAt(c, t.i, r);
        var bad = hits.some(function (f) { return f.o === "violation"; });
        var tag = el("button", "b-tag " + (bad ? "v" : "u"), r);
        tag.type = "button";
        tag.title = title(r) + (bad ? " · violation" : " · needs review");
        tag.setAttribute("aria-label", "Open finding " + r + ", " + title(r));
        tag.addEventListener("click", function () { focusFinding(t.i, [r]); });
        meta.append(tag);
      });
      var bubble = el("div", "bubble");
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
        mark.addEventListener("keydown", function (e) { if (e.key === "Enter") focusFinding(t.i, rules); });
        text.appendChild(mark);
      });
      bubble.append(text);
      li.append(meta, bubble);
      var stop = stopAt(c, t.i);
      if (stop) {
        var note = el("div", "g-note");
        var head = el("p", "g-head");
        head.append(shield(), el("strong", "", "Guard would stop this line"), el("span", "g-rule", stop.r));
        note.append(head, el("p", "g-why", stop.w));
        if (stop.h) {
          var say = el("p", "g-say");
          say.append(el("span", "g-say-l", "Say instead"), document.createTextNode(stop.h));
          note.append(say);
        }
        li.append(note);
      }
      return li;
    }
    function replayBar(c) {
      var bar = el("div", "replay");
      var button = el("button", "rp-play");
      button.type = "button";
      var back = el("button", "rp-step", "‹"), next = el("button", "rp-step", "›");
      [[back, "Previous step"], [next, "Next step"]].forEach(function (b) {
        b[0].type = "button";
        b[0].title = b[1];
        b[0].setAttribute("aria-label", b[1]);
      });
      var exit = el("button", "text-btn", "Show the whole call");
      exit.type = "button";
      var pos = el("span", "rp-pos");
      pos.setAttribute("aria-live", "polite");
      bar.append(button, back, next, pos, exit);
      button.addEventListener("click", function () { if (play.running) pause(); else start(); });
      back.addEventListener("click", function () { pause(); if (!play.on) enter(); show(Math.max(0, play.at - 1)); });
      next.addEventListener("click", function () {
        pause();
        if (!play.on) enter();
        show(Math.min(play.items.length - 1, play.at + 1));
      });
      exit.addEventListener("click", leave);
      play.ui = { button: button, back: back, next: next, pos: pos, exit: exit };
      paint();
      return bar;
    }
    function paint() {
      var ui = play.ui;
      if (!ui) return;
      var n = play.items.length, item = play.items[play.at], end = play.at >= n - 1;
      ui.button.replaceChildren(el("i", play.running ? "ic pause" : "ic"),
        document.createTextNode(play.running ? "Pause" : !play.on ? "Replay transcript" : end ? "Replay again" : "Continue"));
      ui.button.setAttribute("aria-label", play.running ? "Pause the replay" : "Replay the transcript turn by turn (text, no audio)");
      ui.back.disabled = !play.on || play.at <= 0;
      ui.next.disabled = !n || (play.on && end);
      ui.exit.hidden = !play.on;
      var where = !play.on || !item ? "" : item.turn
        ? "Turn " + item.turn.i + (item.turn.ts !== null ? " · " + clock(item.turn.ts) : "") : "Event";
      ui.pos.textContent = where ? where + " (" + (play.at + 1) + " of " + n + ")" : "";
    }
    function enter() {
      play.on = true;
      play.at = -1;
      if (tBody) tBody.classList.add("replaying");
      if (stripEl) stripEl.classList.add("replaying");
      $$(".hit", detail).forEach(function (n) { n.classList.remove("hit"); });
    }
    function leave() {
      pause();
      play.on = false;
      play.at = -1;
      play.items.forEach(function (item) { item.node.classList.remove("ahead", "now", "hit"); });
      if (tBody) tBody.classList.remove("replaying");
      if (stripEl) {
        stripEl.classList.remove("replaying");
        $$(".cs-seg", stripEl).forEach(function (b) { b.classList.remove("ahead"); });
      }
      if (playhead) playhead.hidden = true;
      paint();
    }
    function show(k) {
      if (!play.items.length) return;
      play.at = k;
      var seen = {};
      play.items.forEach(function (item, j) {
        item.node.classList.toggle("ahead", j > k);
        item.node.classList.toggle("now", j === k);
        if (j <= k && item.turn) seen[item.turn.i] = true;
      });
      if (stripEl) $$(".cs-seg", stripEl).forEach(function (b) { b.classList.toggle("ahead", !seen[b.dataset.turn]); });
      var item = play.items[k];
      if (playhead) {
        playhead.hidden = false;
        playhead.style.left = item.x * 100 + "%";
      }
      if (tBody) scrollWithin(tBody, item.node, false);
      if (item.turn && item.turn.flag) {
        var match = $$(".finding", side).filter(function (b) { return b.dataset.turn === String(item.turn.i); })[0];
        if (match) { activate(match); if (fScroll) scrollWithin(fScroll, match, false); }
      }
      paint();
    }
    function arrive(k) {
      show(k);
      var item = play.items[k];
      if (!play.running) return;
      if (item.turn && stopAt(selected, item.turn.i)) {
        // stop where the guard steps in
        pause();
        item.node.classList.add("hit");
        return;
      }
      if (k >= play.items.length - 1) pause(); else schedule();
    }
    function schedule() {
      clearTimeout(play.timer);
      var item = play.items[play.at];
      var chars = item && item.turn ? item.turn.seg.reduce(function (n, p) { return n + p[0].length; }, 0) : 0;
      // reading pace, not the call's real time
      var wait = item && item.turn ? Math.min(2200, Math.max(700, 250 + 18 * chars)) : 450;
      play.timer = setTimeout(function () {
        if (current !== "calls" || !play.on) { pause(); return; }
        arrive(play.at + 1);
      }, wait);
    }
    function start() {
      if (!play.items.length) return;
      var restart = !play.on || play.at >= play.items.length - 1;
      play.running = true;
      if (restart) { enter(); arrive(0); } else { paint(); schedule(); }
    }
    function pause() {
      clearTimeout(play.timer);
      play.timer = null;
      play.running = false;
      paint();
    }
    function seek(turn) {
      pause();
      var k = -1;
      play.items.forEach(function (item, j) { if (item.turn && item.turn.i === turn) k = j; });
      if (k !== -1) show(k);
    }
    function renderTranscript(c) {
      pause();
      play = { on: false, running: false, at: -1, items: [], timer: null, ui: null };
      stripEl = null;
      playhead = null;
      var head = el("div", "t-head");
      var heading = el("div", "t-title");
      var nav = el("div", "t-nav");
      nav.append(navButton("Previous call (k)", "↑", -1), navButton("Next call (j)", "↓", 1));
      heading.append(el("h2", "", c.id), el("span", "badge " + VERDICT[c.v][1], VERDICT[c.v][2]), nav);
      var kv = el("dl", "kv");
      [["Purpose", c.p], ["Language", c.l], ["Agent", c.av], ["Started", when(c.t)],
       ["Length", c.d !== null ? clock(c.d) : ""], ["Turns", String(c.turns.length)]].forEach(function (pair) {
        if (!pair[1]) return;
        var wrap = el("div");
        wrap.append(el("dt", "", pair[0]), el("dd", "", pair[1]));
        kv.append(wrap);
      });
      head.append(heading, kv);
      if (c.dr.length) head.append(el("p", "t-warn", "Rules in fail-closed mode on this call: " + c.dr.join(", ")));
      var spans = spansOf(c);
      if (c.turns.length) head.append.apply(head, callStrip(c, spans));
      var body = el("ol", "turns chat");
      var items = c.turns.map(function (t, n) { return { t: t.ts, n: n, turn: t }; });
      c.ev.forEach(function (e, n) {
        items.push({ t: spans.timed && e.t !== null ? e.t : Infinity, n: 1e6 + n, ev: e });
      });
      if (spans.timed) items.sort(function (a, b) { return (a.t - b.t) || (a.n - b.n); });
      var x = 0;
      items.forEach(function (item) {
        var node;
        if (item.ev) {
          node = el("li", "event");
          if (item.ev.t !== null) node.append(el("span", "ev-t", clock(item.ev.t)));
          node.append(document.createTextNode(item.ev.x));
          if (spans.timed && item.ev.t !== null) x = Math.min(1, item.ev.t / spans.total);
        } else {
          node = turnNode(c, item.turn);
          x = spans.at[item.n][1];
        }
        body.appendChild(node);
        play.items.push({ node: node, turn: item.turn || null, x: x });
      });
      if (c.turns.length) head.append(replayBar(c));
      tBody = el("div", "t-body");
      tBody.append(body);
      tBody.addEventListener("scroll", hideTip, { passive: true });
      detail.replaceChildren(head, tBody);
    }

    // findings
    function nextStep(c, f) {
      if (f.o === "violation") return "Confirm the evidence, then record it against agent " + c.av + ".";
      if (f.i !== null) {
        return "Read turn " + f.i + " (listen to the audio if speech recognition was unsure), "
          + "then mark it a violation or clear it.";
      }
      return "Check the call's inputs, then mark it a violation or clear it.";
    }
    function share(x) { return (x * 100 >= 1 ? Math.round(x * 100) : Math.round(x * 1000) / 10) + "%"; }
    function flow(f) {
      // the cascade's steps, with the one that decided this finding marked
      var steps = [["T1", "Cue words"], ["T2", "Classifier"], ["T3", "Review"]];
      var list = el("ol", "flow");
      list.setAttribute("aria-label", "Detection steps");
      steps.forEach(function (step) {
        var item = el("li", step[0] === f.tier ? "on" : "", step[1]);
        if (step[0] === f.tier) item.setAttribute("aria-current", "step");
        list.append(item);
      });
      return list;
    }
    function gauge(f) {
      var band = RULES[f.r] && RULES[f.r].band;
      if (!band || f.sc === null || f.sc === undefined) return null;
      var lo = band[0], hi = band[1], wrap = el("figure", "gauge");
      var track = el("div", "g-track");
      track.setAttribute("role", "img");
      track.setAttribute("aria-label", "Score " + f.sc.toFixed(2) + "; clear below " + lo.toFixed(2)
        + ", violation from " + hi.toFixed(2));
      [["g-clear", 0, lo], ["g-review", lo, hi], ["g-fail", hi, 1]].forEach(function (z) {
        var zone = el("span", "g-zone " + z[0]);
        zone.style.left = z[1] * 100 + "%";
        zone.style.width = Math.max(0, z[2] - z[1]) * 100 + "%";
        track.append(zone);
      });
      var mark = el("span", "g-mark");
      mark.style.left = Math.min(1, Math.max(0, f.sc)) * 100 + "%";
      mark.append(el("span", "g-val", f.sc.toFixed(2)));
      track.append(mark);
      var scale = el("div", "g-scale");
      [["g-clear", "clear below " + lo.toFixed(2)], ["g-review", "review"],
       ["g-fail", "violation from " + hi.toFixed(2)]].forEach(function (k) {
        var key = el("span", "g-key");
        key.append(el("i", k[0]), document.createTextNode(k[1]));
        scale.append(key);
      });
      var cap = el("figcaption", "g-cap", "Thresholds are calibrated so that at most " + share(band[2])
        + " of violations score below the clear line and at most " + share(band[3])
        + " of clean turns reach the violation line, for wording like the calibration set.");
      wrap.append(track, scale, cap);
      return wrap;
    }
    function layer(label, open) {
      var box = el("details", "f-more");
      if (open) box.open = true;
      var summary = el("summary");
      summary.append(el("span", "chev"), document.createTextNode(label));
      var dl = el("dl", "f-body");
      box.append(summary, dl);
      box.addEventListener("click", function (e) { e.stopPropagation(); });
      return { box: box, row: function (term, value) {
        var wrap = el("div"), dd = el("dd");
        if (typeof value === "string") dd.textContent = value; else dd.append(value);
        wrap.append(el("dt", "", term), dd);
        dl.append(wrap);
        return wrap;
      }, dl: dl };
    }
    function findingCard(c, f) {
      var rule = RULES[f.r] || {};
      var box = el("article", "finding " + (f.o === "violation" ? "v" : "u"));
      box.tabIndex = 0;
      box.dataset.rule = f.r;
      box.dataset.turn = f.i === null ? "" : String(f.i);
      // 1. what happened
      var heading = el("h3", "f-title");
      heading.append(dot(f.s), el("span", "", title(f.r)), el("span", "f-id", f.r));
      var meta = el("p", "f-meta", f.s.charAt(0).toUpperCase() + f.s.slice(1) + " · decided by "
        + (TIER[f.tier] || f.tier));
      var what = el("p", "f-msg", f.w || f.m);
      // 2. the evidence, and what to do about it
      var ev = el("p", "f-ev");
      if (f.i !== null) {
        var jump = el("button", "jump", "Turn " + f.i);
        jump.type = "button";
        jump.addEventListener("click", function (e) { e.stopPropagation(); goTurn(f.i, f.r); });
        ev.append(jump);
        if (f.e) ev.append(el("q", "", f.e));
      } else {
        ev.append(el("span", "", "The whole call (call metadata or history)"));
      }
      var stop = f.i !== null ? stopAt(c, f.i) : null;
      var guarded = null;
      if (stop) {
        guarded = el("p", "f-guard");
        guarded.append(shield(), document.createTextNode("The inline guard would have stopped this line before it was spoken"
          + (stop.r === f.r ? "." : " (" + stop.r + ", " + title(stop.r) + ").")));
      }
      var next = el("p", "f-next");
      next.append(el("span", "f-next-l", "Next"), document.createTextNode(nextStep(c, f)));
      // 3. the policy and how it was detected
      var how = layer("Policy and how it was detected");
      if (rule.h) how.row("Expected of the agent", rule.h);
      if (rule.how) how.row("How it is checked", rule.how);
      if (rule.l === "fuzzy") {
        var decided = el("div");
        decided.append(flow(f));
        var g = gauge(f);
        if (g) decided.append(g);
        how.row("Where it was decided", decided);
      }
      // 4. verification
      var proof = layer("Reference and verification");
      if (f.c) proof.row("Rule reference", f.c);
      proof.row("Detector output", el("code", "", f.m));
      proof.row("Confidence", f.k.toFixed(2) + (f.o === "violation" ? " (decided alone)" : " (needs a person)"));
      if (POLICY) proof.row("Policy", el("code", "", POLICY.slice(0, 19) + "…"));
      var link = el("a", "go", "Rule details and detector statistics");
      link.setAttribute("href", "#rules?rule=" + encodeURIComponent(f.r));
      proof.row("Rule", link);
      box.append(heading, meta, what, ev);
      if (guarded) box.append(guarded);
      box.append(next, how.box, proof.box);
      box.addEventListener("click", function () { if (f.i !== null) goTurn(f.i, f.r); else activate(box); });
      box.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && e.target === box && f.i !== null) goTurn(f.i, f.r);
      });
      return box;
    }
    function renderFindings(c) {
      var head = el("div", "pane-head");
      head.append(el("span", "pane-title", "Findings"));
      fScroll = el("div", "f-scroll");
      if (!c.f.length) {
        var box = el("div", "empty");
        box.append(el("p", "empty-title", "No findings"), el("p", "", "Every rule that applies to this call passed."));
        fScroll.append(box);
        side.replaceChildren(head, fScroll);
        return;
      }
      var violations = c.f.filter(function (f) { return f.o === "violation"; });
      var review = c.f.filter(function (f) { return f.o !== "violation"; });
      var sum = el("span", "f-sum");
      if (violations.length) sum.append(el("span", "chip bad", plural(violations.length, "violation", "violations")));
      if (review.length) sum.append(el("span", "chip warn", review.length + " to review"));
      head.append(sum);
      [["Violations", "bad", violations], ["Needs review", "warn", review]].forEach(function (group) {
        if (!group[2].length) return;
        var section = el("section", "f-group");
        var heading = el("h3", "f-group-title");
        heading.append(dot(group[1]), document.createTextNode(group[0] + " · " + group[2].length));
        section.append(heading);
        ordered(group[2]).forEach(function (f) { section.append(findingCard(c, f)); });
        fScroll.append(section);
      });
      side.replaceChildren(head, fScroll);
    }
    function activate(box) {
      $$(".finding.active", side).forEach(function (b) { b.classList.remove("active"); });
      if (box) box.classList.add("active");
    }
    function goTurn(turn, rule) {
      if (play.on) leave();
      selectedTurn = turn;
      writeHash();
      var li = $('.turn[data-turn="' + turn + '"]', detail);
      if (li && tBody) {
        scrollWithin(tBody, li, true);
        li.classList.remove("pulse");
        void li.offsetWidth;
        li.classList.add("pulse");
      }
      if (stripEl) $$(".cs-seg", stripEl).forEach(function (b) { b.classList.toggle("cur", b.dataset.turn === String(turn)); });
      var match = $$(".finding", side).filter(function (b) {
        return b.dataset.turn === String(turn) && (!rule || b.dataset.rule === rule);
      })[0];
      activate(match || null);
      if (match && fScroll) scrollWithin(fScroll, match, false);
    }
    function focusFinding(turn, rules) {
      var match = $$(".finding", side).filter(function (b) {
        return b.dataset.turn === String(turn) && rules.indexOf(b.dataset.rule) !== -1;
      })[0];
      if (!match) return;
      activate(match);
      if (fScroll) scrollWithin(fScroll, match, false);
      match.focus({ preventScroll: true });
    }
    function reveal(c) {
      // keep the chosen call visible in the list without moving the page
      var index = shown.indexOf(c);
      if (index === -1) return;
      if (index >= limit) { limit = index + 1; renderList(); }
      var row = $('.call-row[data-id="' + c.id + '"]', list);
      if (row) scrollWithin(list, row, false);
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
      var other = el("div", "empty");
      other.append(el("p", "empty-title", "Findings"), el("p", "", "Nothing to show."));
      side.replaceChildren(other);
    }
    function refresh() {
      limit = PAGE;
      syncControls();
      renderList();
      if (!selected || shown.indexOf(selected) === -1) {
        if (shown.length) select(shown[0]); else { showNothing(); writeHash(); }
      } else {
        renderTranscript(selected);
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
