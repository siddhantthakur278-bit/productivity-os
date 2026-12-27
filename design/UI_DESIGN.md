# HUD design specification (hand-off for Antigravity)

An original sci-fi command-centre interface. Do not copy any film's artwork, logos, typefaces,
character names or sounds.

## What exists already
| File | Role |
|---|---|
| `web/app/hud/engine/hud.js` | framework-free rendering, commands, voice, data rain |
| `web/app/hud/engine/hud.css` | tokens, layout, animation |
| `web/app/hud/engine/pods.js` | 20-pod catalogue (pods 2, 6, 8 built; rest planned) |
| `web/app/hud/page.tsx`, `actions.ts` | Next.js route `/hud` and server-side API calls |
| `design/preview.html` | standalone demo with fake data, built by `design/build_preview.py` |

The plain dashboard at `/` stays as a fallback.

## Look
Two themes, stored per browser.

| Token | phosphor (default) | holo |
|---|---|---|
| background | `#020905` | `#030914` |
| text / dim | `#d6ffe4` / `#6fae87` | `#e3f4ff` / `#7fa7c4` |
| accent / accent2 | `#2dff88` / `#00c2a8` | `#4cc9ff` / `#8b7bff` |
| warning / danger | `#ffb020` / `#ff4d6a` | same |

System monospace only, no web fonts. Panels have cut corners, a 1 px translucent border and blur.
Uppercase, widely spaced panel titles. Red and amber are reserved for real problems.

## Layout
Three columns: left (approvals, attendance, telemetry), centre (orbit and pod inspector), right
(schedule, tasks, events). Header on top, command line at the bottom. Below 1050 px: one column,
orbit first.

## Motion
| Element | Motion | Meaning |
|---|---|---|
| data rain | 20 fps, 20% opacity | ambient |
| three rings | 12-40 s rotation; stop when paused | automation running |
| core | 3.5 s glow | alive |
| panel top line | 6 s sweep | ambient |
| pod node | two pulses | that pod raised a new event |
| new event row | 1.4 s flash | new |
| boot text | about 1.6 s, click to skip | entry |

`prefers-reduced-motion` turns all of it off.

## Behaviour
- Poll `/overview` every 5 s, not while the tab is hidden. Rebuild a panel only when its data changed.
- On a failed request keep the last data and show "link lost".
- Commands: `brief`, `add <task>`, `pause`, `resume`, `pod <n>`, `theme`; `/` focuses, Esc stops voice.
  It is keyword matching, not AI chat.
- "Brief me" reads a rule-built summary with the browser's `speechSynthesis`.

## Data contract (`GET /overview`, see `docs/openapi.json` and `app/api.py`)
`paused`, `agents{total}`, `memory_percent`, `disk_percent`, `jobs{status:count}`,
`tasks[{id,title,due_at}]`, `schedule[{id,title,starts_at}]`,
`attendance{courses[{code,percent,low,must_attend_next,can_miss_next}]}`, `conflicts{at_risk[]}`,
`approvals[{id,summary,payload_hash}]`, `events[{id,event_type,source_pod}]`, `dead_jobs[]`.

## Rules that must not change
1. The API token stays on the server.
2. Render data with `textContent`, never as HTML.
3. Planned pods look offline. Never invent activity or numbers.
4. Sensitive actions go through the approval panel.

## Good next tasks
1. Edit forms for courses, exams and attendance.
2. A failed-jobs panel with replay (`POST /jobs/{id}/replay`).
3. A delete button on tasks (creates an approval).
4. Keyboard navigation around the orbit; contrast audit.
5. Frame-rate and CPU check on the M4 Mac.
6. Login before the dashboard is reachable beyond localhost.

## Prompt to paste into Antigravity
> Read AGENTS.md and design/UI_DESIGN.md. Run the backend and `web` as README.md describes and open
> /hud. First report anything that fails on this Mac, then propose a plan for the "Good next tasks"
> list. Wait for my approval before editing.
