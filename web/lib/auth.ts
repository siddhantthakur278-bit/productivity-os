import "server-only";

import { createHash, createHmac, timingSafeEqual } from "crypto";
import { cookies } from "next/headers";

export const SESSION_COOKIE = "pos_session";
const SESSION_TTL_SECONDS = 60 * 60 * 24 * 7; // 7 days

function sha256(value: string): Buffer {
  return createHash("sha256").update(value).digest();
}

function getSecret(): string {
  return process.env.HUD_SESSION_SECRET || process.env.HUD_PASSWORD || "";
}

export function isAuthEnabled(): boolean {
  return Boolean(process.env.HUD_PASSWORD && process.env.HUD_PASSWORD.length > 0);
}

export function verifyPassword(candidate: string): boolean {
  const expected = process.env.HUD_PASSWORD;
  if (!expected) return false;
  return timingSafeEqual(sha256(candidate), sha256(expected));
}

export function createSessionValue(): string {
  const exp = Math.floor(Date.now() / 1000) + SESSION_TTL_SECONDS;
  const payload = String(exp);
  const sig = createHmac("sha256", getSecret()).update(payload).digest("hex");
  return `${payload}.${sig}`;
}

export function verifySessionValue(raw: string | undefined): boolean {
  if (!raw || !raw.includes(".")) return false;
  const [payload, sig] = raw.split(".", 2);
  if (!payload || !sig || !/^\d+$/.test(payload)) return false;
  const exp = Number(payload);
  if (!Number.isFinite(exp) || exp <= Math.floor(Date.now() / 1000)) return false;
  const expected = createHmac("sha256", getSecret()).update(payload).digest("hex");
  const a = Buffer.from(sig);
  const b = Buffer.from(expected);
  if (a.length !== b.length) return false;
  return timingSafeEqual(a, b);
}

export async function isAuthenticated(): Promise<boolean> {
  if (!isAuthEnabled()) return true;
  const jar = await cookies();
  return verifySessionValue(jar.get(SESSION_COOKIE)?.value);
}

export async function assertAuthenticated(): Promise<void> {
  if (!(await isAuthenticated())) {
    throw new Error("unauthorized");
  }
}

export const SESSION_COOKIE_OPTIONS = {
  httpOnly: true,
  sameSite: "lax" as const,
  secure: process.env.NODE_ENV === "production",
  path: "/",
  maxAge: SESSION_TTL_SECONDS,
};
