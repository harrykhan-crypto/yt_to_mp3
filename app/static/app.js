(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const QUALITIES = { mp3: [128, 192, 320], mp4: [360, 720, 1080] };
  const DEFAULT_Q = { mp3: 192, mp4: 720 };
  const HISTORY_KEY = "tunegrab.history";
  const FILE_TTL_MS = 60 * 60 * 1000;
  const YT_RE = /^(https?:\/\/)?((www|m|music)\.)?(youtube\.com|youtu\.be)\//i;

  const state = { format: "mp3", quality: 192, info: null, infoUrl: "", heights: [360, 720, 1080], busy: false, poll: null };

  async function api(path, body) {
    const res = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    let data = {};
    try { data = await res.json(); } catch (_) {}
    if (res.status === 401 && path !== "/api/login") { showLogin(); }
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

  // ---------- login ----------
  function showLogin() {
    show($("mainView"), false); show($("historyBtn"), false); show($("loginView"));
    setTimeout(() => $("code").focus(), 50);
  }
  function showMain() {
    show($("loginView"), false); show($("mainView")); show($("historyBtn"));
  }
  $("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("loginBtn"); btn.disabled = true; showError($("loginError"), "");
    try { await api("/api/login", { code: $("code").value }); $("code").value = ""; showMain(); prefillFromShare(); }
    catch (err) { showError($("loginError"), err.message); }
    finally { btn.disabled = false; }
  });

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
      if (err.status !== 401) showError($("formError"), err.message);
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
      if (err.status !== 401) showError($("formError"), err.message);
    }
  });

  function setBusy(b) {
    state.busy = b; $("convertBtn").disabled = b; urlInput.readOnly = b;
    $("convertBtn").textContent = b ? "Converting…" : "Convert";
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
        if (err.status === 401) return setBusy(false);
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

  // ---------- boot ----------
  renderQualities(); onUrlChange();
  api("/api/session").then((s) => {
    if (s.authed) { showMain(); prefillFromShare(); } else showLogin();
  }).catch(() => showLogin());
})();
