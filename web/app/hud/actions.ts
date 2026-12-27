"use server";

import { api } from "../api";

const post = (path: string, body?: unknown, method = "POST") =>
  api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });

export async function overview() {
  return api("/overview");
}
export async function setPaused(paused: boolean) {
  await post("/automation", { paused }, "PUT");
}
export async function decide(id: number, approve: boolean, payloadHash: string) {
  await post(`/approvals/${Number(id)}/decision`, { approve, payload_hash: payloadHash });
}
export async function completeTask(id: number) {
  await post(`/tasks/${Number(id)}/done`);
}
export async function addTask(title: string) {
  await post("/tasks", { title });
}
