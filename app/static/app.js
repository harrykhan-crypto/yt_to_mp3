(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const QUALITIES = { mp3: [128, 192, 320], mp4: [360, 720, 1080] };
  const DEFAULT_Q = { mp3: 192, mp4: 720 };
  const HISTORY_KEY = "takeaudio.history";
  const FILE_TTL_MS = 60 * 60 * 1000;
  const YT_RE = /^(https?:\/\/)?((www|m|music)\.)?(youtube\.com|youtu\.be)\//i;

  const state = { format: "mp3", quality: 192, info: null, infoUrl: "", heights: [360, 720, 1080], busy: false, poll: null };

  async function api(path, body) {
    const res = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    let data = {};
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) {
      const detail = typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.";
      const err = new Error(detail); err.status = res.status; throw err;
    }
    return data;
  }

  const show = (el, on = true) => { el.hidden = !on; };
  function showError(el, msg) { el.textContent = msg; show(el, !!msg); }
  const fmtTime = (s) => {
    if (!s && s !== 0) return "";
    s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(sec).padStart(2, "0");
  };

  // ---------- format & quality ----------
  function renderQualities() {
    const box = $("qualities"); box.innerHTML = "";
    const list = QUALITIES[state.format];
    if (!list.includes(state.quality)) state.quality = DEFAULT_Q[state.format];
    if (state.format === "mp4" && !state.heights.includes(state.quality)) {
      state.quality = state.heights.filter((h) => h <= DEFAULT_Q.mp4).pop() || state.heights[0];
    }
    for (const q of list) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "chip"; b.setAttribute("role", "radio");
      b.textContent = state.format === "mp3" ? q + "k" : q + "p";
      b.setAttribute("aria-checked", String(q === state.quality));
      if (state.format === "mp4" && !state.heights.includes(q)) { b.disabled = true; b.title = "Not available for this video"; }
      if (state.busy) b.disabled = true;
      b.addEventListener("click", () => { state.quality = q; renderQualities(); });
      box.appendChild(b);
    }
  }
  document.querySelectorAll("[data-format]").forEach((b) => b.addEventListener("click", () => {
    state.format = b.dataset.format;
    document.querySelectorAll("[data-format]").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    renderQualities();
  }));

  // ---------- link input & preview ----------
  const urlInput = $("url");
  let infoTimer = null;
  function onUrlChange() {
    const v = urlInput.value.trim();
    show($("clearBtn"), !!v); show($("pasteBtn"), !v && !!navigator.clipboard?.readText);
    showError($("formError"), "");
    clearTimeout(infoTimer);
    if (!v) { resetResult(); return; }
    if (!YT_RE.test(v)) return;
    infoTimer = setTimeout(() => loadInfo(v), 350);
  }
  urlInput.addEventListener("input", onUrlChange);
  $("clearBtn").addEventListener("click", () => { urlInput.value = ""; onUrlChange(); urlInput.focus(); });
  $("pasteBtn").addEventListener("click", async () => {
    try { urlInput.value = (await navigator.clipboard.readText()).trim(); onUrlChange(); }
    catch (_) { urlInput.focus(); }
  });

  function resetResult() {
    if (state.busy) return;
    state.info = null; state.infoUrl = ""; state.heights = [360, 720, 1080];
    show($("resultCard"), false); renderQualities();
  }

  function setCard({ title, sub, thumb, loading }) {
    show($("resultCard"));
    $("title").textContent = title || ""; $("sub").textContent = sub || "";
    $("title").classList.toggle("skeleton", !!loading); $("sub").classList.toggle("skeleton", !!loading);
    if (loading) { $("title").textContent = "Loading video title"; $("sub").textContent = "Artist · 0:00"; }
    const img = $("thumb");
    if (thumb) { img.src = thumb; show(img); } else { img.removeAttribute("src"); show(img, false); }
  }

  async function loadInfo(url) {
    if (state.busy || url === state.infoUrl) return;
    state.infoUrl = url;
    show($("progressWrap"), false); show($("downloadBtn"), false); show($("againBtn"), false);
    setCard({ loading: true });
    try {
      const info = await api("/api/info", { url });
      if (state.infoUrl !== url) return;
      state.info = info; state.heights = info.heights || state.heights;
      setCard({ title: info.title, sub: [info.artist, fmtTime(info.duration)].filter(Boolean).join(" · "), thumb: info.thumbnail });
      renderQualities();
    } catch (err) {
      if (state.infoUrl !== url) return;
      state.infoUrl = ""; show($("resultCard"), false);
      showError($("formError"), err.message);
    }
  }

  // ---------- convert ----------
  $("convertForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = urlInput.value.trim();
    showError($("formError"), "");
    if (!url) { showError($("formError"), "Paste a YouTube link first."); urlInput.focus(); return; }
    if (!YT_RE.test(url)) { showError($("formError"), "That doesn't look like a YouTube link."); return; }
    setBusy(true);
    const format = state.format, quality = state.quality;
    if (!state.info || state.infoUrl !== url) setCard({ loading: true });
    show($("downloadBtn"), false); show($("againBtn"), false);
    setProgress(0, "Starting…");
    try {
      const { job_id } = await api("/api/convert", { url, format, quality });
      pollJob(job_id, { url, format, quality });
    } catch (err) {
      setBusy(false); show($("progressWrap"), false);
      if (!state.info) show($("resultCard"), false);
      showError($("formError"), err.message);
    }
  });

  function setBusy(b) {
    state.busy = b; $("convertBtn").disabled = b; urlInput.readOnly = b;
    $("convertLabel").textContent = b ? "Converting…" : "Convert";
    document.querySelectorAll(".chip").forEach((c) => { if (b) c.dataset.wasDisabled = c.disabled; c.disabled = b || c.dataset.wasDisabled === "true"; });
    if (!b) renderQualities();
  }

  function setProgress(p, label) {
    show($("progressWrap"));
    const bar = $("bar");
    bar.classList.toggle("indeterminate", p <= 1);
    $("barFill").style.width = p <= 1 ? "" : p + "%";
    bar.setAttribute("aria-valuenow", String(p));
    $("pct").textContent = p <= 1 ? "" : p + "%";
    $("stage").textContent = label;
  }

  function pollJob(id, req) {
    clearTimeout(state.poll);
    const tick = async () => {
      try {
        const job = await api("/api/jobs/" + id);
        if (job.status === "done") return finish(job, req);
        if (job.status === "error") throw new Error(job.error || "Conversion failed. Please try again.");
        const label = job.status === "queued" ? "Waiting in line…" : job.progress >= 90 ? "Finishing up…" : "Converting…";
        setProgress(job.progress, label);
        state.poll = setTimeout(tick, 800);
      } catch (err) {
        if (!err.status && navigator.onLine === false) { state.poll = setTimeout(tick, 2000); return; }
        setBusy(false); show($("progressWrap"), false); showError($("formError"), err.message);
        show($("againBtn"));
      }
    };
    tick();
  }

  function finish(job, req) {
    setBusy(false); setProgress(100, "Ready");
    const href = "/api/jobs/" + job.id + "/file";
    const a = $("downloadBtn"); a.href = href; a.setAttribute("download", job.filename || "");
    $("downloadLabel").textContent = "Download " + req.format.toUpperCase();
    show(a); show($("againBtn"));
    if (!state.info) setCard({ title: (job.filename || "").replace(/\.(mp3|mp4)$/, ""), sub: req.format.toUpperCase() });
    else $("sub").textContent = [state.info.artist, fmtTime(state.info.duration), req.format.toUpperCase() + " " + req.quality + (req.format === "mp3" ? "k" : "p")].filter(Boolean).join(" · ");
    confetti();
    addHistory({ id: job.id, url: req.url, format: req.format, quality: req.quality, filename: job.filename,
      title: state.info?.title || job.filename, artist: state.info?.artist || "", thumb: state.info?.thumbnail || "", at: Date.now() });
    a.focus();
  }

  $("againBtn").addEventListener("click", () => {
    urlInput.value = ""; onUrlChange(); show($("progressWrap"), false); urlInput.focus();
  });

  // ---------- history ----------
  const loadHistory = () => { try { return JSON.parse(localStorage.getItem(HISTORY_KEY)) || []; } catch (_) { return []; } };
  function addHistory(item) {
    const list = loadHistory().filter((h) => h.id !== item.id);
    list.unshift(item);
    try { localStorage.setItem(HISTORY_KEY, JSON.stringify(list.slice(0, 10))); } catch (_) {}
  }
  function renderHistory() {
    const ul = $("historyList"); ul.innerHTML = "";
    const list = loadHistory();
    show($("historyEmpty"), !list.length);
    for (const h of list) {
      const li = document.createElement("li");
      const img = document.createElement("img"); img.alt = ""; if (h.thumb) img.src = h.thumb;
      const meta = document.createElement("div"); meta.className = "meta";
      const t = document.createElement("span"); t.className = "title"; t.textContent = h.title;
      const s = document.createElement("span"); s.className = "muted sub";
      s.textContent = [h.artist, h.format.toUpperCase() + " " + h.quality + (h.format === "mp3" ? "k" : "p")].filter(Boolean).join(" · ");
      meta.append(t, s);
      let action;
      if (Date.now() - h.at < FILE_TTL_MS - 60000) {
        action = document.createElement("a"); action.href = "/api/jobs/" + h.id + "/file";
        action.setAttribute("download", h.filename || ""); action.textContent = "Save";
      } else {
        action = document.createElement("button"); action.type = "button"; action.textContent = "Again";
        action.addEventListener("click", () => {
          $("historySheet").close(); urlInput.value = h.url;
          document.querySelector(`[data-format="${h.format}"]`).click();
          state.quality = h.quality; renderQualities(); onUrlChange();
        });
      }
      li.append(img, meta, action); ul.appendChild(li);
    }
  }
  $("historyBtn").addEventListener("click", () => { renderHistory(); $("historySheet").showModal(); });
  $("closeHistory").addEventListener("click", () => $("historySheet").close());
  $("historySheet").addEventListener("click", (e) => { if (e.target === $("historySheet")) $("historySheet").close(); });

  // ---------- share target (?url= / ?text=) ----------
  function prefillFromShare() {
    const p = new URLSearchParams(location.search);
    const shared = p.get("url") || p.get("text") || p.get("title") || "";
    const m = shared.match(/https?:\/\/\S+/);
    if (m) { urlInput.value = m[0]; onUrlChange(); history.replaceState(null, "", "/"); }
  }

  // ---------- fun stuff ----------
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // typing headline (screen readers get the static h1 text)
  const PHRASES = [["Take your audio,", "fast and easy."], ["Are you waiting? Why?", "Let's go, do it!"]];
  function typeLoop() {
    const a = $("typedA"), b = $("typedB");
    if (!a || reduced) return;
    let i = 0;
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    async function type(el, text) { for (let k = 1; k <= text.length; k++) { el.textContent = text.slice(0, k); await sleep(55); } }
    async function erase(el) { while (el.textContent) { el.textContent = el.textContent.slice(0, -1); await sleep(25); } }
    (async () => {
      await sleep(2600);
      for (;;) {
        await erase(b); await erase(a);
        i = (i + 1) % PHRASES.length;
        await sleep(250);
        await type(a, PHRASES[i][0]); await type(b, PHRASES[i][1]);
        await sleep(3200);
      }
    })();
  }

  // sound wave bars
  function buildWave() {
    const w = $("wave"); if (!w) return;
    const n = window.innerWidth >= 960 ? 48 : 26;
    for (let k = 0; k < n; k++) {
      const i = document.createElement("i");
      i.style.animationDelay = (-(k * 0.09) % 1.4).toFixed(2) + "s";
      i.style.height = (35 + 65 * Math.abs(Math.sin(k * 0.6))).toFixed(0) + "%";
      w.appendChild(i);
    }
  }

  // scroll reveal
  function setupReveal() {
    const els = document.querySelectorAll(".reveal");
    if (!("IntersectionObserver" in window) || reduced) { els.forEach((e) => e.classList.add("in")); return; }
    const io = new IntersectionObserver((entries) => entries.forEach((en) => {
      if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
    }), { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
    els.forEach((e) => io.observe(e));
  }

  // confetti when a download is ready
  function confetti() {
    if (reduced) return;
    const c = $("confetti"), ctx = c.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    c.width = innerWidth * dpr; c.height = innerHeight * dpr; ctx.scale(dpr, dpr);
    const colors = ["#E2561B", "#C2410C", "#F6CDAE", "#F59E5B", "#2B1A10", "#FFD166"];
    const parts = Array.from({ length: 140 }, () => ({
      x: innerWidth / 2 + (Math.random() - 0.5) * 120, y: innerHeight * 0.45,
      vx: (Math.random() - 0.5) * 14, vy: -Math.random() * 14 - 4,
      s: 5 + Math.random() * 6, r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.3,
      c: colors[(Math.random() * colors.length) | 0],
    }));
    const start = performance.now();
    (function frame(t) {
      ctx.clearRect(0, 0, innerWidth, innerHeight);
      for (const p of parts) {
        p.vy += 0.35; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
        ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillStyle = p.c;
        ctx.fillRect(-p.s / 2, -p.s / 3, p.s, p.s / 1.6); ctx.restore();
      }
      if (t - start < 2600) requestAnimationFrame(frame); else ctx.clearRect(0, 0, innerWidth, innerHeight);
    })(start);
  }

  // ---------- boot ----------
  renderQualities(); onUrlChange(); prefillFromShare();
  buildWave(); setupReveal(); typeLoop();
})();
