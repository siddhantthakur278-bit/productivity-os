"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ password }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(data.error || "Access denied");
        setBusy(false);
        return;
      }
      router.replace("/hud");
      router.refresh();
    } catch {
      setError("Network error");
      setBusy(false);
    }
  }

  return (
    <main
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        background: "#020905",
        color: "#d6ffe4",
        fontFamily: 'ui-monospace, "SF Mono", Menlo, Consolas, monospace',
        padding: 16,
      }}
    >
      <form
        onSubmit={onSubmit}
        style={{
          width: "min(100%, 380px)",
          background: "rgba(6, 28, 16, 0.8)",
          border: "1px solid rgba(45, 255, 136, 0.35)",
          padding: 24,
          display: "grid",
          gap: 12,
        }}
      >
        <h1 style={{ margin: 0, fontSize: 16, letterSpacing: "0.3em", color: "#2dff88" }}>
          PRODUCTIVITY//OS
        </h1>
        <p style={{ margin: 0, fontSize: 12, color: "#6fae87" }}>
          Enter your HUD password to unlock command access.
        </p>
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="HUD password"
          autoComplete="current-password"
          required
          style={{
            background: "transparent",
            color: "#d6ffe4",
            border: "1px solid rgba(45, 255, 136, 0.35)",
            padding: "8px 10px",
            font: "inherit",
          }}
        />
        <button
          type="submit"
          disabled={busy}
          style={{
            background: "rgba(45, 255, 136, 0.14)",
            color: "#2dff88",
            border: "1px solid rgba(45, 255, 136, 0.5)",
            padding: "8px 12px",
            cursor: busy ? "wait" : "pointer",
            font: "inherit",
            letterSpacing: "0.15em",
            textTransform: "uppercase",
          }}
        >
          {busy ? "Verifying…" : "Unlock HUD"}
        </button>
        {error ? (
          <div role="alert" style={{ fontSize: 12, color: "#ff4d6a" }}>
            {error}
          </div>
        ) : null}
      </form>
    </main>
  );
}
