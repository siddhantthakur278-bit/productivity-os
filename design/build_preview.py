"""Builds design/preview.html: the same HUD source, inlined, with in-memory demo data."""
import pathlib

root = pathlib.Path(__file__).resolve().parent.parent
eng = root / "web/app/hud/engine"
css = (eng / "hud.css").read_text()
pods = (eng / "pods.js").read_text().replace("export const", "const")
hud = (eng / "hud.js").read_text().replace('import { PODS } from "./pods.js";\n', "").replace("export function", "function")
demo = """
const at = (h) => new Date(Date.now() + h * 3600e3).toISOString();
const state = {
  paused: false, agents: { total: 15 }, memory_percent: 41, disk_percent: 18, jobs: { succeeded: 128 }, dead_jobs: [],
  tasks: [{ id: 1, title: "Revise CS301 Midterm", due_at: at(40) }, { id: 2, title: "MA201: Problem set 4", due_at: at(70) }],
  schedule: [{ id: 1, title: "Revise CS301 Midterm", starts_at: at(3) }, { id: 2, title: "MA201: Problem set 4", starts_at: at(20) }],
  attendance: { courses: [{ code: "CS301", percent: 68.4, low: true, must_attend_next: 5, can_miss_next: 0 },
    { code: "MA201", percent: 91, low: false, must_attend_next: 0, can_miss_next: 4 }] },
  conflicts: { at_risk: [] },
  approvals: [{ id: 1, summary: "Delete task: old draft notes", payload_hash: "demo" }],
  events: [{ id: "a", event_type: "ATTENDANCE_LOW", source_pod: 8 }, { id: "b", event_type: "EXAM_CRUNCH_MODE", source_pod: 8 }],
};
let n = 3;
const adapter = {
  demo: true,
  overview: async () => structuredClone(state),
  setPaused: async (p) => { state.paused = p; },
  decide: async (id) => { state.approvals = state.approvals.filter((a) => a.id !== id); },
  completeTask: async (id) => { state.tasks = state.tasks.filter((t) => t.id !== id); },
  deleteTask: async (id) => {
    const t = state.tasks.find((x) => x.id === id);
    if (t) state.approvals.push({ id: n++, summary: `Delete task: ${t.title}`, payload_hash: "demo" });
  },
  replayJob: async (id) => { state.dead_jobs = state.dead_jobs.filter((j) => j.id !== id); },
  addTask: async (title) => { state.tasks.push({ id: n++, title, due_at: null });
    state.events.unshift({ id: "e" + n, event_type: "DEADLINE_APPROACHING", source_pod: 2 }); },
  addCourse: async (code) => {
    state.attendance.courses.push({ code: code.toUpperCase(), percent: 100, low: false, must_attend_next: 0, can_miss_next: 0 });
  },
  getBriefings: async () => [
    { pod_id: 6, title: "System Supervisor Briefing", summary: "Automation is active. Demo preview data." },
    { pod_id: 2, title: "Tasks & Schedule Briefing", summary: `${state.tasks.length} open task(s).` },
  ],
  getBudget: async () => ({ daily_spend_usd: 0, daily_budget_usd: 0.5, daily_percent: 0,
    monthly_spend_usd: 0, monthly_budget_usd: 15, monthly_percent: 0, tier: "normal" }),
};
mount(document.getElementById("hud"), adapter);
"""
html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Productivity OS HUD preview</title><style>body{{margin:0}}{css}</style></head>
<body><div id="hud"></div><script>
{pods}
{hud}
{demo}</script></body></html>
"""
(root / "design/preview.html").write_text(html)
