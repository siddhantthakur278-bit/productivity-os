"use server";

import { revalidatePath } from "next/cache";
import { api } from "./api";

async function send(path: string, method: string, body?: unknown) {
  await api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
  revalidatePath("/");
}

export async function setPaused(paused: boolean) {
  await send("/automation", "PUT", { paused });
}

export async function decide(id: number, approve: boolean, payloadHash: string) {
  await send(`/approvals/${id}/decision`, "POST", { approve, payload_hash: payloadHash });
}

export async function completeTask(id: number) {
  await send(`/tasks/${id}/done`, "POST");
}

export async function deleteTask(id: number) {
  await send(`/tasks/${id}`, "DELETE");
}

export async function replayJob(id: number) {
  await send(`/jobs/${id}/replay`, "POST");
}

export async function addTask(form: FormData) {
  const due = String(form.get("due") ?? "");
  await send("/tasks", "POST", {
    title: String(form.get("title")),
    estimate_minutes: Number(form.get("minutes")),
    // datetime-local has no zone; the dashboard assumes TZ_OFFSET (default IST).
    due_at: due ? `${due}:00${process.env.TZ_OFFSET ?? "+05:30"}` : null,
  });
}
