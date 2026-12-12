// The noise and signal backdrop (docs/specs/2026-12-11-noise-signal-backdrop-design.md).
// Left: noise, a dotted amber sound wave that ripples under the cursor. Right: signal, an
// indigo sine wave that glows under it. Full strength on Home; faded, slower, and deaf to
// the mouse on other pages; hidden on phones; a still frame for reduced motion.
// app/style.py inlines this file and fills in __PALETTE__ from style.LIGHT and style.DARK.
(() => {
  if (window.bvbBackdrop) return;                 // Streamlit re-sends this script on every rerun
  window.bvbBackdrop = true;
  const PALETTE = __PALETTE__;
  const cv = document.createElement("canvas");
  cv.id = "bvb-backdrop";
  cv.setAttribute("aria-hidden", "true");
  const ctx = cv.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const mouse = { x: -1e4, y: -1e4 };
  addEventListener("mousemove", e => { mouse.x = e.clientX; mouse.y = e.clientY; });
  document.addEventListener("mouseleave", () => { mouse.x = mouse.y = -1e4; });
  const rand = (a, b) => a + Math.random() * (b - a);
  let W = 0, H = 0, cols = [], glow = 0, shownAs = "", lastStill = 0;

  const scheme = () => document.documentElement.dataset.bvbScheme === "dark" ? "dark" : "light";
  const home = () => location.pathname.replace(/\/+$/, "") === "";
  const hexA = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${n >> 8 & 255},${n & 255},${a})`; };

  function attach() {                             // keep the canvas in the page, first, behind everything
    const app = document.querySelector(".stApp");
    if (app && cv.parentNode !== app) app.prepend(cv);
  }
  function resize() {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    W = innerWidth; H = innerHeight;
    cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cols = [];
    for (let x = 6; x < W * .36; x += 8) cols.push({ x, jt: rand(.35, 1), jb: rand(.1, 1), tt: rand(.35, 1), tb: rand(.1, 1) });
    shownAs = "";
  }
  // The middle stays clear; both sides fade out gradually toward it.
  function frame() {
    const key = `${W}|${home()}|${scheme()}`;
    if (key === shownAs) return;
    shownAs = key;
    const reach = Math.min(W * .24, 340), edge = Math.max(0, home() ? W / 2 - 250 : reach);
    const fade = home() ? Math.min(560, edge) : edge, stops = [];
    for (let i = 0; i <= 10; i++) { const u = i / 10; stops.push([edge - fade + u * fade, 1 - u * u * (3 - 2 * u)]); }
    const L = stops.map(([x, a]) => `rgba(0,0,0,${a.toFixed(3)}) ${x.toFixed(1)}px`);
    const R = stops.slice().reverse().map(([x, a]) => `rgba(0,0,0,${a.toFixed(3)}) ${(W - x).toFixed(1)}px`);
    cv.style.webkitMaskImage = cv.style.maskImage =
      `linear-gradient(to right, ${L.join(", ")}, transparent ${edge}px, transparent ${W - edge}px, ${R.join(", ")})`;
    cv.style.opacity = home() ? 1 : (scheme() === "dark" ? .45 : .4);
  }

  // Noise: dotted columns of random, slowly changing lengths under a travelling outline.
  const envelope = (x, t) => 70 + 55 * Math.sin(x * .012 - t * .0011) + 30 * Math.sin(x * .029 + t * .0006);
  const ring = (x, y, p, T) => { const d = Math.hypot(x - p.x, y - p.y); return d < 160 ? 9 * (1 - d / 160) * Math.sin(d * .12 - T * .02) : 0; };
  function drawNoise(T, p, colors) {
    const mid = H * .5, room = H * .47, soft = v => room * Math.tanh(v / room), size = Math.min(1.5, H / 650) * 2.109375;
    ctx.fillStyle = colors.talk; ctx.globalAlpha = scheme() === "dark" ? .62 : .55;
    for (const c of cols) {
      if (!still && Math.random() < .012) { c.tt = rand(.3, 1); c.tb = rand(.05, 1); }
      c.jt += (c.tt - c.jt) * .03; c.jb += (c.tb - c.jb) * .03;
      const e = Math.max(10, envelope(c.x, T * .45)) * size;
      for (let y = mid - soft(e * c.jt), bot = mid + soft(e * c.jb * .75); y <= bot; y += 4) ctx.fillRect(c.x + ring(c.x, y, p, T) - .9, y, 1.8, 1.8);
    }
    ctx.globalAlpha = 1;
  }

  // Signal: a pure sine wave on the same center line; near the cursor it glows.
  const amp = () => Math.min(H * .2, 190);
  const sine = (x, T) => Math.sin(x * 2 * Math.PI / 300 - T * .0007);
  function drawSignal(T, p, colors) {
    const mid = H * .5, a = amp(), near = p.x > W / 2 ? Math.max(0, 1 - Math.abs(p.y - (mid - a * sine(p.x, T))) / 90) : 0;
    glow += (near - glow) * .12;
    ctx.save(); ctx.shadowColor = colors.build; ctx.shadowBlur = 16 * glow;
    ctx.strokeStyle = hexA(colors.build, .9 + .1 * glow); ctx.lineWidth = 2.2 + 1.2 * glow; ctx.beginPath();
    for (let x = W / 2; x <= W; x += 6) { const y = mid - a * sine(x, T); x === W / 2 ? ctx.moveTo(x, y) : ctx.lineTo(x, y); }
    ctx.stroke(); ctx.restore();
    if (glow > .02) {
      const y = mid - a * sine(p.x, T), g = ctx.createRadialGradient(p.x, y, 0, p.x, y, 120);
      g.addColorStop(0, hexA(colors.build, .55 * glow)); g.addColorStop(.4, hexA(colors.build, .18 * glow)); g.addColorStop(1, hexA(colors.build, 0));
      ctx.fillStyle = g; ctx.fillRect(p.x - 120, y - 120, 240, 240);
      ctx.fillStyle = hexA(colors.build, glow); ctx.beginPath(); ctx.arc(p.x, y, 4 + 2 * glow, 0, 6.29); ctx.fill();
    }
  }

  function draw(now) {
    requestAnimationFrame(draw);
    attach();
    const hidden = innerWidth < 900;
    cv.style.display = hidden ? "none" : "";
    if (hidden) return;
    if (innerWidth !== W || innerHeight !== H) resize();
    if (still && now - lastStill < 1000) return;   // reduced motion: a still frame, refreshed rarely
    lastStill = now;
    frame();
    const colors = PALETTE[scheme()], p = home() ? mouse : { x: -1e4, y: -1e4 }, T = still ? 0 : (home() ? now : now * .5);
    ctx.clearRect(0, 0, W, H);
    drawNoise(T, p, colors);
    drawSignal(T, p, colors);
  }
  requestAnimationFrame(draw);
})();
