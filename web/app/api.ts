import "server-only";

import { assertAuthenticated } from "../lib/auth";

// The token stays on the Next.js server; it is never sent to the browser.
export async function api(path: string, init: RequestInit = {}) {
  await assertAuthenticated();
  const res = await fetch(`${process.env.API_URL ?? "http://127.0.0.1:8000"}${path}`, {
    ...init,
    cache: "no-store",
    headers: { "content-type": "application/json", authorization: `Bearer ${process.env.API_TOKEN}` },
  });
  if (!res.ok) throw new Error(`API ${res.status}: ${await res.text()}`);
  return res.json();
}
