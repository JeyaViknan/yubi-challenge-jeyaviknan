"""The report's inline stylesheet and script. No external assets: the page works offline.

The script builds every piece of call data into the page with `textContent`, never
`innerHTML`, so a transcript cannot inject markup or script into the report.
"""

CSS = """
:root {
  --bg: #ffffff; --fg: #1f2328; --muted: #656d76; --line: #d0d7de; --panel: #f6f8fa;
  --accent: #0969da; --c2: #bc4c00; --c3: #1a7f37; --bad: #cf222e; --warn: #9a6700;
  --mark: #fff1a8;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117; --fg: #e6edf3; --muted: #8d96a0; --line: #30363d; --panel: #161b22;
    --accent: #4493f8; --c2: #f0883e; --c3: #3fb950; --bad: #f85149; --warn: #d29922;
    --mark: #5c4a00;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg);
  font: 14px/1.5 -apple-system, "Segoe UI", system-ui, sans-serif; }
header, main, footer { max-width: 1200px; margin: 0 auto; padding: 0 20px; }
header { padding-top: 20px; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 18px; margin: 32px 0 8px; padding-top: 8px; border-top: 1px solid var(--line); }
h3 { font-size: 15px; margin: 20px 0 6px; }
nav a { color: var(--accent); margin-right: 14px; text-decoration: none; }
p.lead { color: var(--muted); margin: 0 0 8px; }
.muted { color: var(--muted); }
.mono, pre, code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }
pre.statement { background: var(--panel); border: 1px solid var(--line); border-radius: 6px;
  padding: 12px; overflow-x: auto; white-space: pre; }
.health { display: inline-block; font-weight: 700; padding: 2px 10px; border-radius: 12px;
  color: #fff; }
.health.HEALTHY { background: var(--c3); } .health.DEGRADED { background: var(--bad); }
.health.UNKNOWN { background: var(--muted); }
table { border-collapse: collapse; margin: 6px 0 12px; }
th, td { border-bottom: 1px solid var(--line); padding: 4px 8px; text-align: left;
  vertical-align: top; }
th { background: var(--panel); font-weight: 600; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.wide { overflow-x: auto; }
.charts { display: flex; flex-wrap: wrap; gap: 16px; }
.charts figure { margin: 0; flex: 1 1 520px; max-width: 580px; }
figcaption { color: var(--muted); font-size: 12.5px; }
.legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12.5px; margin: 0 0 4px; }
.swatch { display: inline-block; width: 10px; height: 10px; border-radius: 50%;
  margin-right: 5px; vertical-align: -1px; }
.swatch.s1 { background: var(--accent); } .swatch.s2 { background: var(--c2); }
.swatch.ring { border: 2.5px solid var(--c2); } .swatch.ring1 { border: 2.5px solid var(--accent); }
.swatch.ref { border: 1px dashed var(--muted); border-radius: 0; height: 0; width: 14px; }
.swatch.bad { border: 2.5px solid var(--bad); }
svg.chart { width: 100%; height: auto; background: var(--panel); border: 1px solid var(--line);
  border-radius: 6px; }
svg .grid { stroke: var(--line); stroke-width: 0.6; }
svg .axis { stroke: var(--muted); stroke-width: 1; }
svg .guide { stroke: var(--bad); stroke-dasharray: 4 3; stroke-width: 1; }
svg text { fill: var(--fg); font-size: 11px; }
svg text.tick, svg text.note { fill: var(--muted); }
svg text.strong { fill: var(--fg); font-weight: 600; }
svg .line { fill: none; stroke-width: 2; }
svg .line.s1 { stroke: var(--accent); } svg .dot.s1 { fill: var(--accent); }
svg .line.s2 { stroke: var(--c2); } svg .dot.s2 { fill: var(--c2); }
svg .line.ref { stroke: var(--muted); stroke-dasharray: 3 3; stroke-width: 1; }
svg .dot.ref { fill: none; }
svg .mark { fill: none; stroke-width: 2.5; }
svg .mark.s1 { stroke: var(--accent); } svg .mark.s2 { stroke: var(--c2); }
svg .mark.s3 { stroke: var(--c3); } svg .mark.bad { stroke: var(--bad); }
.badge { display: inline-block; min-width: 72px; text-align: center; font-size: 11.5px;
  font-weight: 700; border-radius: 4px; padding: 1px 6px; color: #fff; }
.v-PASS { background: var(--c3); } .v-FAIL { background: var(--bad); }
.v-ESCALATE { background: var(--warn); }
.ok { color: var(--c3); font-weight: 600; } .miss { color: var(--bad); font-weight: 600; }
.warn { color: var(--warn); }
.explorer { display: grid; grid-template-columns: 340px 1fr; gap: 12px; min-height: 480px; }
.filters { display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 10px; align-items: center; }
.filters select, .filters input { font: inherit; padding: 3px 6px; background: var(--bg);
  color: var(--fg); border: 1px solid var(--line); border-radius: 4px; }
#call-list { border: 1px solid var(--line); border-radius: 6px; max-height: 640px;
  overflow-y: auto; }
.call-row { display: flex; gap: 8px; align-items: center; width: 100%; padding: 5px 8px;
  background: none; border: 0; border-bottom: 1px solid var(--line); color: var(--fg);
  font: inherit; text-align: left; cursor: pointer; }
.call-row:hover, .call-row.selected { background: var(--panel); }
#call-detail { border: 1px solid var(--line); border-radius: 6px; padding: 10px 12px;
  max-height: 640px; overflow-y: auto; }
.detail-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
table.findings td { font-size: 12.5px; }
table.findings tr.link { cursor: pointer; }
table.findings tr.link:hover { background: var(--panel); }
.o-violation { color: var(--bad); font-weight: 600; } .o-uncertain { color: var(--warn); }
.transcript { margin-top: 10px; }
.turn { display: grid; grid-template-columns: 92px 1fr auto; gap: 8px; padding: 3px 6px;
  border-left: 3px solid transparent; }
.turn.agent .who { color: var(--accent); } .turn.customer .who { color: var(--muted); }
.turn.flagged { border-left-color: var(--bad); background: var(--panel); }
.who { font-size: 12px; font-weight: 600; }
.asr { font-size: 11px; color: var(--muted); } .asr.low { color: var(--bad); font-weight: 600; }
mark { background: var(--mark); color: inherit; border-radius: 2px; padding: 0 1px; }
footer { color: var(--muted); padding: 24px 20px 40px; font-size: 12.5px; }
@media (max-width: 860px) { .explorer { grid-template-columns: 1fr; } }
"""

JS = """
(function () {
  "use strict";

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // Per-rule table: show the rows of one data split.
  const split = document.getElementById("split");
  if (split) {
    const apply = function () {
      document.querySelectorAll("tr[data-split]").forEach(function (row) {
        row.hidden = row.dataset.split !== split.value;
      });
    };
    split.addEventListener("change", apply);
    apply();
  }

  // Call explorer.
  const source = document.getElementById("calls-data");
  if (!source) return;
  const data = JSON.parse(source.textContent);
  const calls = data.calls;
  const list = document.getElementById("call-list");
  const detail = document.getElementById("call-detail");
  const count = document.getElementById("call-count");
  const verdict = document.getElementById("f-verdict");
  const rule = document.getElementById("f-rule");
  const severity = document.getElementById("f-severity");
  const search = document.getElementById("f-search");
  const LIMIT = 400;

  const rules = new Set();
  calls.forEach(function (c) { c.f.forEach(function (f) { rules.add(f.r); }); });
  Array.from(rules).sort().forEach(function (name) {
    const option = el("option", "", name);
    option.value = name;
    rule.appendChild(option);
  });

  function matches(c) {
    if (verdict.value && c.v !== verdict.value) return false;
    if (rule.value && !c.f.some(function (f) { return f.r === rule.value; })) return false;
    if (severity.value && !c.f.some(function (f) { return f.s === severity.value; })) return false;
    const query = search.value.trim().toLowerCase();
    return !query || c.id.toLowerCase().indexOf(query) !== -1;
  }

  function renderList() {
    const shown = calls.filter(matches);
    const fragment = document.createDocumentFragment();
    shown.slice(0, LIMIT).forEach(function (c) {
      const row = el("button", "call-row");
      row.type = "button";
      const flagged = Array.from(new Set(c.f.map(function (f) { return f.r; }))).join(" ");
      row.append(el("span", "badge v-" + c.v, c.v), el("span", "mono", c.id),
                 el("span", "muted", flagged));
      row.addEventListener("click", function () { show(c, row); });
      fragment.appendChild(row);
    });
    list.replaceChildren(fragment);
    count.textContent = shown.length > LIMIT
      ? shown.length + " calls match; the first " + LIMIT + " are listed"
      : shown.length + " calls match";
  }

  function findingsTable(c) {
    const table = el("table", "findings");
    const header = el("tr");
    ["Rule", "Severity", "Outcome", "Tier", "Turn", "Confidence", "Cite", "Why"]
      .forEach(function (h) { header.appendChild(el("th", "", h)); });
    table.appendChild(header);
    c.f.forEach(function (f) {
      const row = el("tr");
      const cells = [f.r, f.s, f.o, f.tier, f.i === null ? "call" : String(f.i),
                     f.k.toFixed(2), f.c, f.m];
      cells.forEach(function (value, index) {
        row.appendChild(el("td", index === 2 ? "o-" + f.o : "", value));
      });
      if (f.i !== null) {
        row.className = "link";
        row.addEventListener("click", function () {
          const turn = detail.querySelector('[data-turn="' + f.i + '"]');
          if (turn) turn.scrollIntoView({ block: "center" });
        });
      }
      table.appendChild(row);
    });
    return table;
  }

  function transcript(c) {
    const box = el("div", "transcript");
    c.turns.forEach(function (t) {
      const line = el("div", "turn " + (t.sp === "A" ? "agent" : "customer"));
      line.dataset.turn = String(t.i);
      if (t.flag) line.classList.add("flagged");
      line.appendChild(el("span", "who", t.i + " " + (t.sp === "A" ? "Agent" : "Customer")));
      const text = el("span", "text");
      t.seg.forEach(function (piece) {
        if (piece[1]) {
          const mark = el("mark", "", piece[0]);
          mark.title = piece[1];
          text.appendChild(mark);
        } else {
          text.appendChild(document.createTextNode(piece[0]));
        }
      });
      line.appendChild(text);
      if (t.asr !== null) {
        const low = t.asr < data.asr_trust ? " low" : "";
        line.appendChild(el("span", "asr" + low, "ASR " + t.asr.toFixed(2)));
      }
      box.appendChild(line);
    });
    return box;
  }

  function show(c, row) {
    list.querySelectorAll(".selected").forEach(function (r) { r.classList.remove("selected"); });
    if (row) row.classList.add("selected");
    const head = el("div", "detail-head");
    head.append(el("span", "badge v-" + c.v, c.v), el("strong", "mono", c.id),
                el("span", "muted", c.p + " · " + c.l + " · agent " + c.av + " · " + c.t));
    const parts = [head];
    if (c.dr.length) parts.push(el("p", "warn", "Degraded-mode rules: " + c.dr.join(", ")));
    parts.push(c.f.length ? findingsTable(c)
                          : el("p", "muted", "No findings: every applicable rule passed."));
    parts.push(transcript(c));
    if (c.ev.length) parts.push(el("p", "muted mono", "Events: " + c.ev.join(" · ")));
    detail.replaceChildren.apply(detail, parts);
  }

  [verdict, rule, severity].forEach(function (control) {
    control.addEventListener("change", renderList);
  });
  search.addEventListener("input", renderList);
  renderList();
})();
"""
