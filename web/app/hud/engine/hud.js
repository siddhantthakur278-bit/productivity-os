import { PODS } from "./pods.js";

// Framework-free HUD. `adapter` supplies data and actions; all data is written with textContent.
export function mount(root, adapter) {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wallpaper = new URLSearchParams(location.search).get("mode") === "wallpaper";
  const lite = reduced || wallpaper;
  const timers = [], cleanups = [], signatures = {}, seen = new Set();
  let data = null, selected = 6, alive = true, raf = 0, refreshing = false, lastOnlineAll = null;

  const el = (tag, props = {}, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (k === "text") node.textContent = v;
      else node.setAttribute(k, v);
    }
    node.append(...kids.filter((k) => k !== null && k !== false));
    return node;
  };
  const when = (iso) => iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short",
    day: "numeric", hour: "2-digit", minute: "2-digit" }) : "no deadline";

  root.classList.add("hud");
  if (wallpaper) root.dataset.mode = "wallpaper";
  try { root.dataset.theme = localStorage.getItem("hud-theme") || "phosphor"; } catch { root.dataset.theme = "phosphor"; }

  // ---- static skeleton
  const status = el("span", { class: "dim", role: "status", "aria-live": "polite", text: "linking…" });
  const pauseBtn = el("button", { text: "Pause" });
  const panel = (title) => {
    const body = el("div");
    return { box: el("section", { class: "panel" }, el("h2", { text: title }), body), body };
  };
  const approvals = panel("Authorisation required"), attendance = panel("Attendance"), telemetry = panel("Telemetry");
  const deadJobs = panel("Failed jobs"), budgetPanel = panel("AI budget");
  const detail = panel("Pod inspector"), briefingsPanel = panel("Lead briefings");
  const schedule = panel("Schedule"), tasks = panel("Tasks"), events = panel("Event stream");
  detail.body.className = "detail";

  // Compact inline quick-add course form inside Attendance panel
  const courseCodeInput = el("input", { placeholder: "Code (CS301)", "aria-label": "Course code", autocomplete: "off" });
  const courseNameInput = el("input", { placeholder: "Course name", "aria-label": "Course name", autocomplete: "off" });
  const courseForm = el("form", { class: "mini-form" }, courseCodeInput, courseNameInput, el("button", { type: "submit", text: "+ Course" }));
  courseForm.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const code = courseCodeInput.value.trim(), name = courseNameInput.value.trim();
    if (!code || !name || !adapter.addCourse) return;
    courseCodeInput.value = ""; courseNameInput.value = "";
    act(adapter.addCourse(code, name), `Added course: ${code}`);
  });
  if (adapter.addCourse) attendance.box.append(courseForm);

  const orbit = el("div", { class: "orbit" });
  orbit.innerHTML = `<svg viewBox="0 0 400 400" aria-hidden="true">
    <circle cx="200" cy="200" r="172" opacity=".25"/>
    <circle class="spin" cx="200" cy="200" r="142" stroke-dasharray="2 10" opacity=".7"/>
    <circle class="spin rev" cx="200" cy="200" r="116" stroke-width="3" stroke-dasharray="90 40 20 40"/>
    <circle class="spin fast" cx="200" cy="200" r="94" stroke-dasharray="40 18" opacity=".8"/></svg>`;
  const coreCount = el("b", { text: "–" }), coreState = el("span", { class: "dim", text: "offline" });
  orbit.append(el("div", { class: "core" }, coreCount, el("span", { text: "agents online" }), coreState));
  const nodes = PODS.map((pod, i) => {
    const angle = (i / PODS.length) * Math.PI * 2 - Math.PI / 2;
    const node = el("button", { class: `node ${pod.phase === 1 ? "online" : "planned"}`, text: pod.id,
      title: pod.name, "aria-label": `Pod ${pod.id}: ${pod.name}${pod.phase === 1 ? "" : " (planned)"}`,
      style: `left:${50 + 43 * Math.cos(angle)}%;top:${50 + 43 * Math.sin(angle)}%`,
      onclick: () => select(pod.id) });
    orbit.append(node);
    return node;
  });

  const input = el("input", { "aria-label": "Command", autocomplete: "off",
    placeholder: "command: brief · add <task> · course <code> <name> · sync gh · sync cf · pause · resume · pod <n> · theme" });
  const reply = el("div", { class: "dim", role: "status", "aria-live": "polite", text: "Press / for command · [ / ] to step pods · Esc to stop voice." });
  const historyBox = el("div", { class: "history-box", hidden: "" });
  const form = el("form", {}, input, el("button", { type: "submit", text: "Run" }));
  const rain = el("canvas", { class: "rain", "aria-hidden": "true" });
  const micBtn = el("button", { type: "button", text: "Mic", title: "Speak a voice command" });
  const wakeBtn = el("button", { type: "button", text: "Wake: OFF", title: "Hands-free wake word: say 'hey os ...' (one click to allow mic)" });
  const enrollBtn = el("button", { type: "button", text: "Enroll", title: "Save local pitch check (not biometric security)" });
  const logBtn = el("button", { type: "button", text: "History", title: "Show saved voice/command conversation log" });
  const syncBtns = el("div", { class: "btns" },
    micBtn,
    wakeBtn,
    enrollBtn,
    logBtn,
    adapter.syncGithub ? el("button", { text: "Sync GH", onclick: async (ev) => {
      ev.target.disabled = true;
      try {
        const r = await adapter.syncGithub();
        reply.textContent = `GitHub synced: ${r.repos_checked} repos, ${r.stale_count} stale.`;
        await refresh();
      } catch (e) { reply.textContent = `Failed: ${e.message}`; }
      ev.target.disabled = false;
    } }) : null,
    adapter.syncCodeforces ? el("button", { text: "Sync CF", onclick: async (ev) => {
      ev.target.disabled = true;
      try {
        const r = await adapter.syncCodeforces();
        reply.textContent = `Codeforces synced: ${r.submissions_received} subs, ${r.upcoming_contests} contests.`;
        await refresh();
      } catch (e) { reply.textContent = `Failed: ${e.message}`; }
      ev.target.disabled = false;
    } }) : null,
    adapter.syncGmail ? el("button", { text: "Sync Mail", onclick: async (ev) => {
      ev.target.disabled = true;
      try {
        const r = await adapter.syncGmail();
        reply.textContent = `Gmail synced: ${r.new_stored} new, ${r.duplicates_dropped} dupes, ${r.events_emitted} events.`;
        await refresh();
      } catch (e) { reply.textContent = `Failed: ${e.message}`; }
      ev.target.disabled = false;
    } }) : null,
    adapter.classifyEmails ? el("button", { text: "Classify", onclick: async (ev) => {
      ev.target.disabled = true;
      try {
        const r = await adapter.classifyEmails();
        reply.textContent = `Gemini classified ${r.classified} email(s), emitted ${r.events_emitted} event(s).`;
        await refresh();
      } catch (e) { reply.textContent = `Failed: ${e.message}`; }
      ev.target.disabled = false;
    } }) : null,
    el("button", { text: "Brief me", onclick: brief }),
    el("button", { text: "Stop voice", onclick: hush }),
    el("button", { text: "Theme", onclick: theme }),
    pauseBtn);
  const frame = el("div", { class: "frame" },
    el("header", { class: "top panel" }, el("h1", { text: "PRODUCTIVITY//OS" }),
      adapter.demo ? el("span", { class: "tag warn", text: "DEMO DATA" }) : null, status, syncBtns),
    el("div", { class: "left col" }, approvals.box, attendance.box, telemetry.box, deadJobs.box, budgetPanel.box),
    el("div", { class: "mid col" }, orbit, detail.box, briefingsPanel.box),
    el("div", { class: "right col" }, schedule.box, tasks.box, events.box),
    el("div", { class: "cmd panel" }, form, reply, historyBox));
  root.replaceChildren(rain, frame);

  // ---- actions
  async function act(promise, done) {
    try { await promise; reply.textContent = done; await refresh(); }
    catch (e) { reply.textContent = `Failed: ${e.message}`; }
  }
  const action = (label, fn) => el("button", { text: label, onclick: async (ev) => {
    ev.target.disabled = true; await act(fn(), `${label}: done`); ev.target.disabled = false; } });
  pauseBtn.addEventListener("click", () => data && act(adapter.setPaused(!data.paused), data.paused ? "Automation resumed" : "Automation paused"));

  const isOnline = (pod) => Boolean((data && data.agents && data.agents.total >= 100) || pod.phase === 1);

  function select(id) {
    selected = id;
    nodes.forEach((n, i) => n.classList.toggle("selected", PODS[i].id === id));
    const pod = PODS.find((p) => p.id === id);
    detail.body.replaceChildren(
      el("div", {}, el("b", { text: `Pod ${pod.id} · ${pod.name} ` }),
        el("span", { class: "tag", text: isOnline(pod) ? "ONLINE" : `PLANNED · PHASE ${pod.phase}` })),
      ...pod.helpers.map((h) => el("div", { class: "row" }, el("div", { text: h.id }),
        el("div", { class: "dim", text: `${h.does}${h.model ? " · needs model" : ""}` }))));
  }

  function theme() {
    root.dataset.theme = root.dataset.theme === "holo" ? "phosphor" : "holo";
    try { localStorage.setItem("hud-theme", root.dataset.theme); } catch { /* preference only */ }
  }

  // ---- voice: 20 distinct agent voice profiles (single active speaker)
  const LOG_KEY = "hud-conversation-log-v1";
  const MAX_LOG_ENTRIES = 200;
  function loadLog() {
    try { return JSON.parse(localStorage.getItem(LOG_KEY) || "[]"); } catch { return []; }
  }
  function saveLogTurn(role, podId, text) {
    try {
      const items = loadLog();
      items.push({ t: new Date().toISOString(), role, pod_id: podId, text: String(text).slice(0, 500) });
      while (items.length > MAX_LOG_ENTRIES) items.shift();
      localStorage.setItem(LOG_KEY, JSON.stringify(items));
    } catch { /* storage full or blocked */ }
  }
  function renderHistory() {
    const items = loadLog().slice(-20).reverse();
    const clearBtn = el("button", { type: "button", text: "Clear", onclick: () => {
      try { localStorage.removeItem(LOG_KEY); } catch { /* ignore */ }
      renderHistory();
    } });
    const rows = items.length
      ? items.map((i) => el("div", { class: "row" },
          el("div", { text: `${i.role === "user" ? "You" : `Pod ${i.pod_id}`}: ${i.text}` }),
          el("div", { class: "dim", text: when(i.t) })))
      : [el("div", { class: "row dim", text: "No saved conversation yet." })];
    historyBox.replaceChildren(
      el("div", { class: "row" }, el("span", { class: "tag", text: `Saved turns: ${loadLog().length}` }), clearBtn),
      ...rows,
    );
  }
  logBtn.addEventListener("click", () => {
    const show = historyBox.hasAttribute("hidden");
    if (show) { historyBox.removeAttribute("hidden"); renderHistory(); }
    else { historyBox.setAttribute("hidden", ""); }
  });

  const EMOTION_MOD = {
    excited: { pitch: 0.08, rate: 0.04, label: "EXCITED" },
    friendly: { pitch: 0.03, rate: 0.00, label: "FRIENDLY" },
    calm: { pitch: -0.02, rate: -0.05, label: "CALM" },
    focused: { pitch: 0.00, rate: 0.02, label: "FOCUSED" },
    alert: { pitch: 0.06, rate: 0.05, label: "ALERT" },
  };
  const NOVELTY_VOICES_RE = /\b(albert|bad news|bahh|bells|boing|bubbles|cellos|deranged|eddy|flo|fred|good news|grandma|grandpa|hysterical|jester|junior|kathy|organ|pipe organ|princess|ralph|reed|rocko|sandy|shelley|superstar|trinoids|whisper|wobble|zarvox|eloquence)\b/i;
  const PREFERRED_FEMALE_VOICES = [
    "veena", "lekha", "heera", "google हिन्दी", "google english (india)",
    "india", "samantha", "ava", "zoe", "allison", "serena", "karen", "moira",
    "tessa", "kate", "fiona", "victoria", "martha", "google uk english female",
    "google us english", "siri", "susan", "nicky",
  ];
  function pickHumanFemaleVoices() {
    const all = speechSynthesis.getVoices().filter((v) => v.lang && /^(en|hi)/i.test(v.lang) && !NOVELTY_VOICES_RE.test(v.name));
    const indian = all.filter((v) => /^(en-in|hi-in)/i.test(v.lang));
    const pool = indian.length ? indian : all;
    const preferred = [];
    for (const want of PREFERRED_FEMALE_VOICES) {
      const match = pool.find((v) => v.name.toLowerCase().includes(want) && !preferred.includes(v));
      if (match) preferred.push(match);
    }
    for (const v of indian) if (!preferred.includes(v)) preferred.push(v);
    return preferred.length ? preferred : pool;
  }
  function detectEmotion(text, intent = "") {
    const low = String(text || "").toLowerCase();
    if (intent === "request_delete_task" || /\b(alert|warning|failed|error|security|leak|burnout|low attendance|blocked|approval)\b/.test(low)) return "alert";
    if (intent === "play_song" || /\b(welcome|awesome|great|interview|congrats|playing|live|ready)\b/.test(low)) return "excited";
    if (intent === "web_search" || intent === "sync_github" || intent === "sync_codeforces" || /\b(research|read|summary|project|code|contest)\b/.test(low)) return "focused";
    if (intent === "brief" || intent === "pause" || /\b(pausing|calm|sleep|recovery|nominal)\b/.test(low)) return "calm";
    return "friendly";
  }

  let speakCooldownUntil = 0, wakePausedForSpeech = false;
  function speakAs(podId, text, onDone, emotion = "") {
    if (!("speechSynthesis" in window) || !text) { if (onDone) onDone(); return; }
    hush();
    // Physically stop mic recognition while speaking so it can NEVER hear its own voice
    if (wakeRec) {
      wakePausedForSpeech = true;
      try { wakeRec.abort(); } catch { /* ignore */ }
      wakeRec = null;
    }
    const utt = new SpeechSynthesisUtterance(text);
    utt.lang = "en-IN";
    const id = Math.max(1, Math.min(20, Number(podId) || 6));
    const emoKey = emotion || detectEmotion(text);
    const mod = EMOTION_MOD[emoKey] || EMOTION_MOD.friendly;
    const voices = pickHumanFemaleVoices();
    if (voices.length) utt.voice = voices[(id - 1) % voices.length];
    // Warm, natural human pitch & rate range (avoids alien/robotic distortion)
    const basePitch = 1.02 + ((id % 4) * 0.03);
    const baseRate = 0.95 + ((id % 3) * 0.025);
    utt.pitch = Number(Math.max(0.96, Math.min(1.18, basePitch + mod.pitch)).toFixed(2));
    utt.rate = Number(Math.max(0.88, Math.min(1.08, baseRate + mod.rate)).toFixed(2));
    speakCooldownUntil = performance.now() + 30000;
    const finish = () => {
      speakCooldownUntil = performance.now() + 800;
      if (wakePausedForSpeech && wakeActive && alive) {
        wakePausedForSpeech = false;
        wakeRestartTimer = setTimeout(() => { if (wakeActive && alive) startWake(); }, 900);
      }
      if (onDone) onDone();
    };
    utt.onend = finish;
    utt.onerror = finish;
    speechSynthesis.speak(utt);
  }
  function briefingText() {
    const low = (data.attendance?.courses || []).filter((c) => c.low);
    const next = data.schedule[0];
    return [
      `${data.tasks.length} open tasks.`,
      next ? `Next block: ${next.title}, ${when(next.starts_at)}.` : "Nothing scheduled.",
      low.length ? `Attendance is low in ${low.map((c) => c.code).join(", ")}.` : "No attendance warnings.",
      data.approvals.length ? `${data.approvals.length} actions await your approval.` : "",
      data.conflicts?.at_risk?.length ? `${data.conflicts.at_risk.length} items may miss their deadline.` : "",
    ].join(" ");
  }
  function brief() {
    if (!data) return;
    const text = briefingText();
    reply.textContent = text;
    speakAs(selected || 7, text);
  }
  function hush() { if ("speechSynthesis" in window) speechSynthesis.cancel(); }

  // Local acoustic voice-check helper (zero audio upload; NOT cryptographic biometric auth)
  const PROFILE_KEY = "hud-voice-profile-v1";
  const getVoiceProfile = () => {
    try { return JSON.parse(localStorage.getItem(PROFILE_KEY) || "null"); } catch { return null; }
  };
  async function sampleVoicePitch(ms = 1200) {
    if (!navigator.mediaDevices?.getUserMedia) return null;
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    src.connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    const readings = [];
    const end = performance.now() + ms;
    while (performance.now() < end) {
      analyser.getFloatTimeDomainData(buf);
      let rms = 0;
      for (let i = 0; i < buf.length; i++) rms += buf[i] * buf[i];
      rms = Math.sqrt(rms / buf.length);
      if (rms > 0.02) {
        let crossings = 0;
        for (let i = 1; i < buf.length; i++) if ((buf[i - 1] >= 0) !== (buf[i] >= 0)) crossings++;
        readings.push(crossings * (ctx.sampleRate / (2 * buf.length)));
      }
      await new Promise((r) => setTimeout(r, 80));
    }
    stream.getTracks().forEach((t) => t.stop());
    await ctx.close();
    if (!readings.length) return null;
    readings.sort((a, b) => a - b);
    return readings[Math.floor(readings.length / 2)];
  }
  enrollBtn.addEventListener("click", async () => {
    const existing = getVoiceProfile();
    if (existing) {
      try { localStorage.removeItem(PROFILE_KEY); } catch { /* ignore */ }
      enrollBtn.textContent = "Enroll";
      reply.textContent = "Local voice profile cleared.";
      return;
    }
    reply.textContent = "Speak naturally for ~1.5s to record local pitch profile (not biometric security)...";
    enrollBtn.disabled = true;
    try {
      const zcr = await sampleVoicePitch(1500);
      if (zcr === null) {
        reply.textContent = "Could not detect speech energy. Check microphone permission and retry.";
      } else {
        try { localStorage.setItem(PROFILE_KEY, JSON.stringify({ zcr, tolerance: 0.45 })); } catch { /* ignore */ }
        enrollBtn.textContent = "Clear Voice";
        reply.textContent = `Local acoustic check saved (ref ${Math.round(zcr)} Hz). Note: lightweight filter, not cryptographic auth.`;
      }
    } catch (e) { reply.textContent = `Mic error: ${e.message}`; }
    enrollBtn.disabled = false;
  });
  if (getVoiceProfile()) enrollBtn.textContent = "Clear Voice";

  async function submitNaturalCommand(rawText) {
    const trimmed = rawText.trim();
    if (!trimmed) return;
    saveLogTurn("user", selected || 6, trimmed);
    if (adapter.runCommand) {
      try {
        const res = await adapter.runCommand(trimmed);
        if (res.pod_id && PODS.some((p) => p.id === res.pod_id)) select(res.pod_id);
        const emo = detectEmotion(res.reply, res.intent);
        reply.textContent = `[Pod ${res.pod_id} · ${EMOTION_MOD[emo].label}] ${res.reply}`;
        saveLogTurn("agent", res.pod_id, `[${EMOTION_MOD[emo].label}] ${res.reply}`);
        if (!historyBox.hasAttribute("hidden")) renderHistory();
        speakAs(res.pod_id, res.reply.split("\n")[0], undefined, emo);
        if (res.intent === "brief") brief();
        await refresh();
      } catch (e) {
        reply.textContent = `Failed: ${e.message}`;
      }
      return;
    }
    reply.textContent = "Commands: brief, add <task>, course <code> <name>, sync gh, sync cf, pause, resume, pod <1-20>, theme.";
  }

  function startListening(fromAuto = false) {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      if (!fromAuto) reply.textContent = "Speech recognition is unavailable in this browser. Use Safari or Chrome.";
      return;
    }
    if (micBtn.disabled) return;
    const profile = getVoiceProfile();
    micBtn.disabled = true;
    micBtn.textContent = "Listening…";
    try {
      const pitchPromise = profile ? sampleVoicePitch(900).catch(() => null) : Promise.resolve(null);
      const rec = new SR();
      rec.lang = "en-IN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = async (ev) => {
        const transcript = ev.results[0][0].transcript;
        if (profile) {
          const sample = await pitchPromise;
          if (sample !== null) {
            const diff = Math.abs(sample - profile.zcr) / Math.max(1, profile.zcr);
            if (diff > profile.tolerance) {
              reply.textContent = `Voice mismatch (local acoustic check blocked command: "${transcript}").`;
              return;
            }
          }
        }
        input.value = transcript;
        await submitNaturalCommand(transcript);
      };
      rec.onerror = (ev) => {
        if (fromAuto && (ev.error === "not-allowed" || ev.error === "service-not-allowed")) {
          reply.textContent = "Click Mic to speak a voice command.";
        } else {
          reply.textContent = `Voice error: ${ev.error}`;
        }
      };
      rec.onend = () => { micBtn.disabled = false; micBtn.textContent = "Mic"; };
      rec.start();
    } catch (e) {
      reply.textContent = `Mic error: ${e.message}`;
      micBtn.disabled = false;
      micBtn.textContent = "Mic";
    }
  }
  micBtn.addEventListener("click", () => startListening(false));

  // Hands-free continuous voice listener (shows live heard text, avoids double-mic collision)
  const WAKE_KEY = "hud-wake-enabled";
  const WAKE_RE = /\b(?:hey\s+os|hey\s+jarvis|hey\s+buddy|ok\s+os|hello\s+os|computer)\b[\s,:]*(.*)$/i;
  const DIRECT_CMD_RE = /^(?:open|launch|play|search|google|web\s+search|go\s+to|add|remind|create|delete|remove|sync|check|fetch|brief|briefing|summary|status|health|pause|resume|scroll|mute|unmute|volume|pod|kya|batao|kholo|chalao|band|chalu|hello|hi|hey)\b/i;
  let wakeActive = false, wakeRec = null, wakeRestartTimer = null;
  function stopWake() {
    wakeActive = false;
    if (wakeRestartTimer) { clearTimeout(wakeRestartTimer); wakeRestartTimer = null; }
    try { localStorage.setItem(WAKE_KEY, "0"); } catch { /* ignore */ }
    wakeBtn.textContent = "Wake: OFF";
    if (wakeRec) { try { wakeRec.stop(); } catch { /* ignore */ } wakeRec = null; }
  }
  function startWake() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { reply.textContent = "Voice recognition requires Chrome or Safari."; return; }
    if (wakeRec) { try { wakeRec.stop(); } catch { /* ignore */ } wakeRec = null; }
    if (wakeRestartTimer) { clearTimeout(wakeRestartTimer); wakeRestartTimer = null; }
    wakeActive = true;
    try { localStorage.setItem(WAKE_KEY, "1"); } catch { /* ignore */ }
    wakeBtn.textContent = "Wake: ON";
    const rec = new SR();
    rec.lang = "en-IN";
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = async (ev) => {
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        if (("speechSynthesis" in window && speechSynthesis.speaking) || performance.now() < speakCooldownUntil) continue;
        const res = ev.results[i];
        const chunk = (res[0]?.transcript || "").trim();
        if (!chunk) continue;
        if (!res.isFinal) {
          reply.textContent = `Listening: "${chunk}"`;
          continue;
        }
        const m = chunk.match(WAKE_RE);
        if (m) {
          const cmd = (m[1] || "").trim();
          if (!cmd) {
            speakAs(6, "Haan bolo, main sun rahi hoon.", undefined, "friendly");
            reply.textContent = "Haan bolo, main sun rahi hoon.";
          } else {
            input.value = cmd;
            await submitNaturalCommand(cmd);
          }
        } else if (DIRECT_CMD_RE.test(chunk) || chunk.split(/\s+/).length >= 3) {
          input.value = chunk;
          await submitNaturalCommand(chunk);
        } else {
          reply.textContent = `Heard: "${chunk}" (say a command or start with "Hey OS")`;
        }
      }
    };
    rec.onerror = (ev) => {
      if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
        stopWake();
        reply.textContent = "Mic permission blocked! Click the lock/mic icon in your browser address bar, allow Microphone, then click Wake: OFF.";
      } else if (ev.error === "audio-capture") {
        stopWake();
        reply.textContent = "No microphone detected. Check Mac System Settings → Sound → Input.";
      } else if (ev.error !== "no-speech" && ev.error !== "aborted") {
        reply.textContent = `Voice status: ${ev.error}`;
      }
    };
    rec.onend = () => {
      wakeRec = null;
      if (wakeActive && alive && !wakePausedForSpeech) {
        wakeRestartTimer = setTimeout(() => { if (wakeActive && alive && !wakePausedForSpeech) startWake(); }, 500);
      }
    };
    wakeRec = rec;
    try {
      rec.start();
      reply.textContent = "Listening live (Wake: ON). Bol kar command do — jaise 'open chrome' ya 'Hey OS ...'.";
    } catch (e) {
      wakeRec = null;
      reply.textContent = `Click anywhere or click Wake to start mic (${e.message}).`;
    }
  }
  wakeBtn.addEventListener("click", () => (wakeActive ? stopWake() : startWake()));
  cleanups.push(() => {
    if (wakeRestartTimer) clearTimeout(wakeRestartTimer);
    if (wakeRec) { try { wakeRec.stop(); } catch { /* ignore */ } }
  });

  // Auto-resume Wake mode on reload (default ON in interactive mode once mic permission is granted)
  let wakePref = "1";
  try { wakePref = localStorage.getItem(WAKE_KEY) ?? "1"; } catch { /* ignore */ }
  if (!wallpaper && !adapter.demo && wakePref !== "0") {
    const resumeWakeOnGesture = () => {
      if (!wakeActive && alive) startWake();
      removeEventListener("pointerdown", resumeWakeOnGesture);
      removeEventListener("keydown", resumeWakeOnGesture);
    };
    timers.push(setTimeout(() => { if (!wakeActive && alive) startWake(); }, 1200));
    addEventListener("pointerdown", resumeWakeOnGesture, { once: true });
    addEventListener("keydown", resumeWakeOnGesture, { once: true });
    cleanups.push(() => {
      removeEventListener("pointerdown", resumeWakeOnGesture);
      removeEventListener("keydown", resumeWakeOnGesture);
    });
  }

  // Auto-greet once on open in interactive mode (not passive wallpaper) and start listening
  let greeted = false;
  function maybeAutoGreet() {
    if (greeted || wallpaper || adapter.demo) return;
    greeted = true;
    const msg = `Welcome back! Saare ${data.agents.total} agents online hain. Bolo, aaj kya help karoon?`;
    reply.textContent = msg;
    saveLogTurn("agent", 6, msg);
    if (!historyBox.hasAttribute("hidden")) renderHistory();
    speakAs(6, msg, () => {
      if (alive && !wakeActive && wakePref !== "0") startWake();
    });
  }

  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const raw = input.value.trim();
    const [cmd, ...rest] = raw.split(/\s+/);
    const arg = rest.join(" ");
    input.value = "";
    if (cmd === "brief") brief();
    else if (cmd === "theme") theme();
    else if (cmd === "pause" || cmd === "resume") act(adapter.setPaused(cmd === "pause"), `Automation ${cmd}d`);
    else if (cmd === "add" && arg) act(adapter.addTask(arg.slice(0, 200)), `Added: ${arg}`);
    else if (cmd === "course" && rest.length >= 2 && adapter.addCourse) {
      act(adapter.addCourse(rest[0], rest.slice(1).join(" ")), `Added course: ${rest[0]}`);
    } else if (cmd === "sync" && arg === "gh" && adapter.syncGithub) {
      act(adapter.syncGithub(), "GitHub sync completed");
    } else if (cmd === "sync" && arg === "cf" && adapter.syncCodeforces) {
      act(adapter.syncCodeforces(), "Codeforces sync completed");
    } else if (cmd === "pod" && PODS.some((p) => p.id === Number(arg))) {
      const pid = Number(arg);
      select(pid);
      speakAs(pid, `Pod ${pid}, ${PODS.find((p) => p.id === pid).name}, online.`);
    } else submitNaturalCommand(raw);
  });
  const keys = (ev) => {
    const typing = document.activeElement && ["INPUT", "TEXTAREA"].includes(document.activeElement.tagName);
    if (ev.key === "/" && !typing) { ev.preventDefault(); input.focus(); }
    else if (ev.key === "Escape") hush();
    else if (!typing && (ev.key === "]" || ev.key === "ArrowRight")) { select(selected >= 20 ? 1 : selected + 1); }
    else if (!typing && (ev.key === "[" || ev.key === "ArrowLeft")) { select(selected <= 1 ? 20 : selected - 1); }
  };
  addEventListener("keydown", keys);
  cleanups.push(() => removeEventListener("keydown", keys));

  // ---- rendering: a panel is rebuilt only when its data changes, so focus is not stolen
  function draw(name, value, target, build, empty) {
    const sig = JSON.stringify(value);
    if (signatures[name] === sig) return;
    signatures[name] = sig;
    const rows = build(value);
    target.body.replaceChildren(...(rows.length ? rows : [el("div", { class: "row dim", text: empty })]));
  }
  const row = (left, right, cls = "") => el("div", { class: `row ${cls}` }, left, right);
  const meter = (label, percent, bad) => el("div", { class: "row" }, el("div", { style: "width:100%" },
    el("div", { text: label }), el("div", { class: "bar" },
      el("i", { class: bad ? "bad" : "", style: `width:${Math.min(100, percent || 0)}%` }))));

  function render() {
    status.textContent = data.paused ? "automation paused" : "systems nominal";
    status.className = data.paused ? "warn" : data.dead_jobs.length ? "bad" : "dim";
    if (!data.paused && data.dead_jobs.length) status.textContent = `${data.dead_jobs.length} failed job(s)`;
    pauseBtn.textContent = data.paused ? "Resume" : "Pause";
    orbit.parentElement.classList.toggle("paused", data.paused);
    coreCount.textContent = data.agents.total;
    const onlineAll = data.agents.total >= 100;
    coreState.textContent = data.paused ? "paused" : onlineAll ? "all pods online" : "of 100 planned";
    if (lastOnlineAll !== onlineAll) {
      lastOnlineAll = onlineAll;
      nodes.forEach((n, i) => {
        const online = isOnline(PODS[i]);
        n.classList.toggle("online", online);
        n.classList.toggle("planned", !online);
        n.setAttribute("aria-label", `Pod ${PODS[i].id}: ${PODS[i].name}${online ? "" : " (planned)"}`);
      });
      select(selected);
    }

    draw("approvals", data.approvals, approvals, (list) => list.map((a) => row(el("div", { text: a.summary }),
      el("div", {}, action("Approve", () => adapter.decide(a.id, true, a.payload_hash)), " ",
        action("Reject", () => adapter.decide(a.id, false, a.payload_hash))))), "Nothing pending");
    draw("attendance", data.attendance?.courses || [], attendance, (list) => list.map((c) => meter(
      `${c.code} ${c.percent ?? "–"}% · ${!c.low ? `can miss ${c.can_miss_next}` : c.must_attend_next === null
        ? "target unreachable" : `attend next ${c.must_attend_next}`}`, c.percent, c.low)), "No courses yet");
    draw("telemetry", [data.memory_percent, data.disk_percent, data.jobs], telemetry, ([mem, disk, jobs]) => [
      meter(`Server memory ${mem}%`, mem, mem > 85), meter(`Server disk ${disk}%`, disk, disk > 90),
      row(el("div", { class: "dim", text: "Jobs" }), el("div", { text: Object.entries(jobs).map(([k, v]) => `${k} ${v}`).join(" · ") || "none" }))], "");
    draw("dead_jobs", data.dead_jobs || [], deadJobs, (list) => list.map((j) =>
      row(el("div", {}, el("div", { class: "bad", text: `#${j.id} ${j.agent_id}` }),
          el("div", { class: "dim", text: String(j.error || "failed").slice(0, 120) })),
        adapter.replayJob ? action("Replay", () => adapter.replayJob(j.id)) : null)), "No failed jobs");
    draw("schedule", data.schedule.slice(0, 7), schedule, (list) => list.map((b) =>
      row(el("div", { text: b.title }), el("div", { class: "dim", text: when(b.starts_at) }))), "Nothing scheduled");
    draw("tasks", data.tasks.slice(0, 7), tasks, (list) => list.map((t) =>
      row(el("div", {}, el("div", { text: t.title }), el("div", { class: "dim", text: when(t.due_at) })),
        el("div", { class: "btns" },
          action("Done", () => adapter.completeTask(t.id)),
          adapter.deleteTask ? el("button", { class: "bad", text: "Del", title: "Request delete approval", onclick: async (ev) => {
            ev.target.disabled = true;
            await act(adapter.deleteTask(t.id), `Delete approval requested: ${t.title}`);
            ev.target.disabled = false;
          } }) : null))), "No open tasks");

    const first = seen.size === 0;
    draw("events", data.events.slice(0, 8), events, (list) => list.map((e) => {
      const fresh = !first && !seen.has(e.id);
      seen.add(e.id);
      if (fresh && !reduced) {
        const node = nodes[e.source_pod - 1];
        node.classList.remove("pulse"); void node.offsetWidth; node.classList.add("pulse");
      }
      return row(el("div", { text: e.event_type }), el("div", { class: "dim", text: `pod ${e.source_pod}` }), fresh ? "new" : "");
    }), "No events yet");
  }

  async function refresh() {
    if (refreshing || !alive) return;
    refreshing = true;
    try {
      const [ovRes, brRes, budRes] = await Promise.allSettled([
        adapter.overview(),
        adapter.getBriefings ? adapter.getBriefings() : Promise.resolve(null),
        adapter.getBudget ? adapter.getBudget() : Promise.resolve(null),
      ]);
      if (!alive) return;
      if (ovRes.status === "fulfilled") {
        data = ovRes.value;
        render();
        maybeAutoGreet();
      } else {
        throw ovRes.reason;
      }
      if (brRes.status === "fulfilled" && brRes.value) {
        draw("briefings", brRes.value, briefingsPanel, (items) => items.map((b) =>
          row(el("div", {}, el("div", { text: b.title }), el("div", { class: "dim", text: b.summary })),
            el("span", { class: "tag", text: `pod ${b.pod_id}` }))), "No briefings");
      }
      if (budRes.status === "fulfilled" && budRes.value) {
        draw("budget", budRes.value, budgetPanel, (b) => [
          meter(`Daily $${b.daily_spend_usd} / $${b.daily_budget_usd} (${b.daily_percent}%)`, b.daily_percent, b.daily_percent >= 90),
          meter(`Monthly $${b.monthly_spend_usd} / $${b.monthly_budget_usd} (${b.monthly_percent}%)`, b.monthly_percent, b.monthly_percent >= 90),
          row(el("div", { class: "dim", text: "Tier" }), el("span", { class: b.tier === "normal" ? "tag" : "tag warn", text: b.tier })),
        ], "No budget data");
      }
    } catch (e) {
      status.textContent = `link lost: ${e.message}${data ? " (showing last data)" : ""}`;
      status.className = "bad";
    } finally {
      refreshing = false;
    }
  }

  // ---- data rain: capped at 20 fps, stopped when hidden, wallpaper mode, or reduced motion
  if (!lite) {
    const ctx = rain.getContext("2d"), glyphs = "0123456789ABCDEF<>[]{}/\\|=+-*", size = 16;
    let drops = [], last = 0;
    const resize = () => {
      rain.width = innerWidth; rain.height = innerHeight;
      drops = Array.from({ length: Math.ceil(innerWidth / size) }, () => Math.random() * -60);
    };
    const step = (t) => {
      raf = requestAnimationFrame(step);
      if (t - last < 50) return;
      last = t;
      ctx.globalCompositeOperation = "destination-out";
      ctx.fillStyle = "rgba(0,0,0,.09)"; ctx.fillRect(0, 0, rain.width, rain.height);
      ctx.globalCompositeOperation = "source-over";
      ctx.fillStyle = getComputedStyle(root).getPropertyValue("--accent");
      ctx.font = `${size}px monospace`;
      drops.forEach((y, i) => {
        ctx.fillText(glyphs[(Math.random() * glyphs.length) | 0], i * size, y * size);
        drops[i] = y * size > rain.height && Math.random() > .975 ? 0 : y + 1;
      });
    };
    resize(); addEventListener("resize", resize);
    cleanups.push(() => removeEventListener("resize", resize));
    raf = requestAnimationFrame(step);

    const boot = el("div", { class: "boot", title: "Click to skip" });
    root.append(boot);
    const lines = ["> boot sequence", "> scheduler ........ link", "> event bus ........ link",
      "> approval gate .... armed", "> welcome back"];
    const end = () => { boot.classList.add("done"); timers.push(setTimeout(() => boot.remove(), 600)); };
    lines.forEach((line, i) => timers.push(setTimeout(() => { boot.textContent += `${line}\n`; }, i * 260)));
    timers.push(setTimeout(end, lines.length * 260 + 300));
    boot.addEventListener("click", end);
  }

  select(selected);
  refresh();
  timers.push(setInterval(() => { if (!document.hidden) refresh(); }, wallpaper ? 15000 : 5000));

  return () => {
    alive = false; hush(); cancelAnimationFrame(raf);
    timers.forEach((t) => { clearTimeout(t); clearInterval(t); });
    cleanups.forEach((f) => f());
    root.replaceChildren();
  };
}
