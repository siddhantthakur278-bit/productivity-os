# Render + Neon Free Deployment Guide

Zero-card PostgreSQL (**Neon**) + free FastAPI hosting (**Render**).

> **Free-tier honesty:** Render's free web service sleeps after **15 minutes of inactivity** and does not
> include a free separate background worker. All API routes (`/overview`, `/briefings`, `/budget`,
> `/sync/*`, `/llm/*`, `/oauth/*`) work cleanly in the cloud. For background scheduling, either run
> `python -m app worker` locally when your Mac is awake or trigger `/sync/*` on a schedule.

## 1. Create Free Neon PostgreSQL Database
1. Sign up at **https://neon.tech** (no card needed).
2. Create a project named `productivity-os`.
3. Copy the **Connection String** (looks like `postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`).
4. Change the prefix from `postgresql://` to **`postgresql+psycopg://`** (required by SQLAlchemy + psycopg3).

## 2. Deploy the API on Render
1. Sign up at **https://render.com** with your GitHub account.
2. Click **New + → Blueprint** → select **`siddhantthakur278-bit/productivity-os`**.
   Render automatically reads [`render.yaml`](../render.yaml).
3. Fill in the prompted environment variables from your local `.env`:
   - `DATABASE_URL` → your `postgresql+psycopg://...` Neon URL
   - `GITHUB_USERNAME`, `GITHUB_TOKEN`
   - `CODEFORCES_HANDLE`
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`
   - `GOOGLE_REDIRECT_URI` → `https://<your-render-app>.onrender.com/oauth/google/callback`
   - `GEMINI_API_KEY`
4. Click **Apply / Deploy** and wait ~2 minutes.
5. Verify health:
   ```bash
   curl https://<your-render-app>.onrender.com/health
   ```
   Expected: `{"status":"ok"}`.

## 3. Connect Your Local `/hud` to Render
1. Copy the generated `API_TOKEN` from Render's **Environment** tab.
2. Update `/Users/siddhant/Downloads/AI_AGENTS/web/.env.local`:
   ```env
   API_URL=https://<your-render-app>.onrender.com
   API_TOKEN=<render_api_token>
   ```
3. Restart `web` (`npm run dev`) and open `http://127.0.0.1:3000/hud`.
