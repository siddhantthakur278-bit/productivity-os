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
export async function deleteTask(id: number) {
  return post(`/tasks/${Number(id)}`, undefined, "DELETE");
}
export async function replayJob(id: number) {
  return post(`/jobs/${Number(id)}/replay`);
}
export async function getBriefings() {
  return api("/briefings");
}
export async function getBudget() {
  return api("/budget");
}
export async function syncGithub() {
  return post("/sync/github");
}
export async function syncCodeforces() {
  return post("/sync/codeforces");
}
export async function syncGmail() {
  return post("/sync/gmail");
}
export async function classifyEmails() {
  return post("/llm/classify-emails");
}
export async function runCommand(text: string) {
  return post("/command", { text });
}
export async function addCourse(code: string, name: string, requiredPercent = 75) {
  return post("/courses", { code, name, required_percent: requiredPercent });
}
export async function addAttendance(courseId: number, sessionDate: string, present: boolean) {
  return post("/attendance", { course_id: courseId, session_date: sessionDate, present });
}
export async function addExam(courseId: number, title: string, startsAt: string) {
  return post("/exams", { course_id: courseId, title, starts_at: startsAt });
}
