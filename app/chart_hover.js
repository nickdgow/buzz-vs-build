// On-line tags (Dec 19, option 3 in docs/specs/assets/2026-12-19-tooltip-options.html): the
// site's hover for every Plotly chart. No floating box: each line gets a dot and a small tag
// in its own color beside it, a thin line joins two lines across the gap between them, and the
// month sits just above the chart. The legend steps aside meanwhile: the tags name the lines. Plotly can't draw this itself, so this script draws it
// over the chart from Plotly's hover events.
// A line takes part when its points carry their tag text in `customdata` (set in
// app/streamlit_app.py, with hoverinfo "none" so Plotly's own box stays hidden).
// app/style.py inlines this file.
(() => {
  if (window.bvbChartHover) return;               // Streamlit re-sends this script on every rerun
  window.bvbChartHover = true;
  const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
  const TAG_H = 18, NUDGE = 20, GAP = 9;

  const month = x => {
    const m = String(x).match(/(\d{4})-(\d{2})/);
    return m ? `${MONTHS[+m[2] - 1]} ${m[1]}` : "";
  };
  const px = (axis, v) => axis._offset + axis.l2p(axis.d2l(v));
  const darkText = color => {                      // dark text on a light tag, white on a dark one
    const c = document.createElement("canvas").getContext("2d");
    c.fillStyle = color; const n = parseInt(c.fillStyle.slice(1), 16);
    if (Number.isNaN(n)) return false;
    return (0.299 * (n >> 16) + 0.587 * (n >> 8 & 255) + 0.114 * (n & 255)) / 255 > 0.62;
  };
  const div = (layer, cls, style, text) => {
    const d = document.createElement("div");
    d.className = cls; Object.assign(d.style, style);
    if (text !== undefined) d.textContent = text;   // tag text is data: never parsed as HTML
    layer.appendChild(d); return d;
  };

  function layerOf(gd) {
    let layer = gd.querySelector(":scope > .bvb-hover");
    if (!layer) {
      if (getComputedStyle(gd).position === "static") gd.style.position = "relative";
      layer = div(gd, "bvb-hover", {});
    }
    return layer;
  }
  function clear(gd) {
    const l = gd.querySelector(":scope > .bvb-hover"); if (l) l.replaceChildren();
    gd.classList.remove("bvb-hovering");
  }

  function draw(gd, event) {
    const pts = (event.points || []).filter(p => typeof p.customdata === "string" && p.customdata
      && p.y !== null && p.y !== undefined && !Number.isNaN(+p.y));
    const layer = layerOf(gd); layer.replaceChildren();
    if (!pts.length) { gd.classList.remove("bvb-hovering"); return; }
    gd.classList.add("bvb-hovering");
    const size = gd._fullLayout._size, right = size.l + size.w;
    const x = px(pts[0].xaxis, pts[0].x);
    const marks = pts.map(p => ({ y: px(p.yaxis, p.y), text: p.customdata,
      color: (p.fullData.line && p.fullData.line.color) || p.fullData.marker.color }));
    if (marks.length > 1) {                        // the gap line: only between the lines
      const ys = marks.map(m => m.y), top = Math.min(...ys), bottom = Math.max(...ys);
      div(layer, "bvb-hover-gap", { left: `${x}px`, top: `${top}px`, height: `${bottom - top}px` });
    }
    marks.forEach(m => div(layer, "bvb-hover-dot", { left: `${x}px`, top: `${m.y}px`, background: m.color }));
    // Tags beside the dots (left of them near the right edge), nudged apart when lines nearly touch.
    const flip = x > right - 120;
    let prev = -Infinity;
    marks.slice().sort((a, b) => a.y - b.y).forEach(m => {
      m.tagY = Math.max(m.y, prev + NUDGE); prev = m.tagY;
      const tag = div(layer, "bvb-hover-tag", { top: `${m.tagY - TAG_H / 2}px`,
        background: m.color, color: darkText(m.color) ? "#121417" : "#fff" }, m.text);
      if (flip) tag.style.right = `${gd.clientWidth - x + GAP}px`; else tag.style.left = `${x + GAP}px`;
    });
    // The month, just above the chart, over the hovered month (kept within the plot's width).
    const date = div(layer, "bvb-hover-date", { top: `${size.t - 3}px` }, month(pts[0].x));
    const half = date.offsetWidth / 2;
    date.style.left = `${Math.max(size.l + half, Math.min(x, right - half))}px`;
  }

  function attach(gd) {
    if (gd.__bvbHover || typeof gd.on !== "function" || !gd._fullLayout) return;
    gd.__bvbHover = true;
    gd.on("plotly_hover", e => draw(gd, e));
    gd.on("plotly_unhover", () => clear(gd));
    gd.addEventListener("mouseleave", () => clear(gd));
  }
  const scan = () => document.querySelectorAll(".js-plotly-plot").forEach(attach);
  new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
  setInterval(scan, 1000);                         // a chart drawn after its node was added
  scan();
})();
