import { redirect } from "next/navigation";

import { isAuthenticated } from "../lib/auth";
import { addTask, completeTask, decide, deleteTask, replayJob, setPaused } from "./actions";
import { api } from "./api";

export const dynamic = "force-dynamic";

const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("en-IN", { timeZone: process.env.TIMEZONE ?? "Asia/Kolkata",
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "no deadline";

export default async function Page() {
  if (!(await isAuthenticated())) {
    redirect("/login");
  }
  let data: any;
  try {
    data = await api("/overview");
  } catch (e) {
    return <p className="bad">Cannot reach the API: {(e as Error).message}</p>;
  }
  const jobs = Object.entries(data.jobs).map(([k, v]) => `${k} ${v}`).join(", ") || "none yet";
  return (
    <>
      <header>
        <div>
          <h1>Productivity OS</h1>
          <small>{data.agents.total} logical agents · memory {data.memory_percent}% · disk {data.disk_percent}% · jobs: {jobs}</small>
        </div>
        <form action={setPaused.bind(null, !data.paused)}>
          <button>{data.paused ? "Resume automation" : "Pause automation"}</button>
        </form>
      </header>
      {data.disk_percent > 90 && <p className="bad">Disk is almost full.</p>}
      <main>
        <section>
          <h2>Waiting for your approval</h2>
          <ul>
            {data.approvals.map((a: any) => (
              <li key={a.id}>
                <span>{a.summary}</span>
                <span>
                  <form action={decide.bind(null, a.id, true, a.payload_hash)}><button>Approve</button></form>{" "}
                  <form action={decide.bind(null, a.id, false, a.payload_hash)}><button>Reject</button></form>
                </span>
              </li>
            ))}
            {!data.approvals.length && <li>Nothing pending</li>}
          </ul>
        </section>
        <section>
          <h2>Schedule</h2>
          <ul>
            {data.schedule.slice(0, 10).map((b: any) => (
              <li key={b.id}><span>{b.title}</span><small>{when(b.starts_at)}</small></li>
            ))}
            {!data.schedule.length && <li>Nothing scheduled</li>}
          </ul>
          {data.conflicts?.at_risk?.map((r: string) => <p className="bad" key={r}>{r}</p>)}
        </section>
        <section>
          <h2>Tasks</h2>
          <form action={addTask}>
            <input name="title" placeholder="New task" required maxLength={200} />
            <input name="due" type="datetime-local" aria-label="Due" />
            <input name="minutes" type="number" min={5} max={2400} defaultValue={60} aria-label="Minutes" />
            <button>Add</button>
          </form>
          <ul>
            {data.tasks.map((t: any) => (
              <li key={t.id}>
                <span>{t.title}<br /><small>{when(t.due_at)}</small></span>
                <span>
                  <form action={completeTask.bind(null, t.id)}><button>Done</button></form>{" "}
                  <form action={deleteTask.bind(null, t.id)}><button>Delete</button></form>
                </span>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h2>Attendance</h2>
          <ul>
            {data.attendance?.courses?.map((c: any) => (
              <li key={c.code}>
                <span>{c.code}: {c.percent ?? "–"}%</span>
                <small className={c.low ? "bad" : ""}>
                  {!c.low ? `can miss ${c.can_miss_next}`
                    : c.must_attend_next === null ? "target unreachable" : `attend next ${c.must_attend_next}`}
                </small>
              </li>
            ))}
            {!data.attendance?.courses?.length && <li>No courses yet</li>}
          </ul>
        </section>
        <section>
          <h2>Recent events</h2>
          <ul>
            {data.events.map((e: any) => (
              <li key={e.id}><span>{e.event_type}</span><small>pod {e.source_pod} · {when(e.created_at)}</small></li>
            ))}
          </ul>
        </section>
        <section>
          <h2>Failed jobs</h2>
          <ul>
            {data.dead_jobs.map((j: any) => (
              <li key={j.id}>
                <span>{j.agent_id}<br /><small className="bad">{j.error}</small></span>
                <form action={replayJob.bind(null, j.id)}><button>Replay</button></form>
              </li>
            ))}
            {!data.dead_jobs.length && <li>None</li>}
          </ul>
        </section>
      </main>
    </>
  );
}
