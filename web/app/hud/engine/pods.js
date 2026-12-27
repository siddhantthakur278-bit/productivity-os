// Phase 1 pods are built; all others are planned and must render as offline.
export const PODS = [
 {
  "id": 1,
  "name": "Email Intelligence",
  "tier": 2,
  "phase": 2,
  "helpers": [
   {
    "id": "sync",
    "does": "incremental fetch by history cursor",
    "model": false
   },
   {
    "id": "dedupe",
    "does": "content hash and thread grouping",
    "model": false
   },
   {
    "id": "classify",
    "does": "rules first, model only when ambiguous",
    "model": true
   },
   {
    "id": "draft",
    "does": "reply draft, never sends",
    "model": true
   }
  ]
 },
 {
  "id": 2,
  "name": "Task, Schedule and Progress",
  "tier": 2,
  "phase": 1,
  "helpers": [
   {
    "id": "deadlines",
    "does": "deadlines within 48 h",
    "model": false
   },
   {
    "id": "planner",
    "does": "fit work into free time",
    "model": false
   },
   {
    "id": "progress",
    "does": "open, overdue, done",
    "model": false
   },
   {
    "id": "conflicts",
    "does": "work that cannot fit",
    "model": false
   }
  ]
 },
 {
  "id": 3,
  "name": "GitHub and Tech Discovery",
  "tier": 3,
  "phase": 2,
  "helpers": [
   {
    "id": "activity",
    "does": "commits, PRs, issues since cursor",
    "model": false
   },
   {
    "id": "stale",
    "does": "stale PRs and issues",
    "model": false
   },
   {
    "id": "discover",
    "does": "repositories by chosen topics",
    "model": false
   },
   {
    "id": "digest",
    "does": "short summary of changes",
    "model": true
   }
  ]
 },
 {
  "id": 4,
  "name": "Competitive Programming Coach",
  "tier": 3,
  "phase": 2,
  "helpers": [
   {
    "id": "sync",
    "does": "submissions and rating",
    "model": false
   },
   {
    "id": "weakness",
    "does": "solve rate by tag and rating",
    "model": false
   },
   {
    "id": "recommend",
    "does": "unsolved problems in target band",
    "model": false
   },
   {
    "id": "contests",
    "does": "upcoming contests as tasks",
    "model": false
   }
  ]
 },
 {
  "id": 5,
  "name": "Opportunities and Applications",
  "tier": 4,
  "phase": 3,
  "helpers": [
   {
    "id": "collect",
    "does": "fetch and dedupe listings",
    "model": false
   },
   {
    "id": "match",
    "does": "filter on skills and eligibility",
    "model": false
   },
   {
    "id": "track",
    "does": "application status and dates",
    "model": false
   },
   {
    "id": "draft",
    "does": "application text for approval",
    "model": true
   }
  ]
 },
 {
  "id": 6,
  "name": "Supervisor, Ideation and Analytics",
  "tier": 1,
  "phase": 1,
  "helpers": [
   {
    "id": "health",
    "does": "queue health",
    "model": false
   },
   {
    "id": "analytics",
    "does": "success rate, failing agents",
    "model": false
   },
   {
    "id": "triage",
    "does": "dead jobs for review",
    "model": false
   },
   {
    "id": "ideas",
    "does": "rank project ideas",
    "model": false
   }
  ]
 },
 {
  "id": 7,
  "name": "Session and Voice Orchestrator",
  "tier": 1,
  "phase": 2,
  "helpers": [
   {
    "id": "agenda",
    "does": "speaking order and time limits",
    "model": false
   },
   {
    "id": "render",
    "does": "speech from text, cached by hash",
    "model": true
   },
   {
    "id": "session",
    "does": "turn-taking, barge-in, recovery",
    "model": false
   },
   {
    "id": "transcript",
    "does": "transcribe, apply retention",
    "model": true
   }
  ]
 },
 {
  "id": 8,
  "name": "Academic Assistant",
  "tier": 2,
  "phase": 1,
  "helpers": [
   {
    "id": "attendance",
    "does": "percentage, classes needed or spare",
    "model": false
   },
   {
    "id": "assignments",
    "does": "mirror into tasks",
    "model": false
   },
   {
    "id": "exam_crunch",
    "does": "exams within 7 days",
    "model": false
   },
   {
    "id": "study_plan",
    "does": "spaced revision sessions",
    "model": false
   }
  ]
 },
 {
  "id": 9,
  "name": "Knowledge and Spaced Repetition",
  "tier": 2,
  "phase": 2,
  "helpers": [
   {
    "id": "ingest",
    "does": "extract text, hash, dedupe",
    "model": false
   },
   {
    "id": "cards",
    "does": "draft flashcards for review",
    "model": true
   },
   {
    "id": "schedule",
    "does": "SM-2 style next review date",
    "model": false
   },
   {
    "id": "search",
    "does": "full-text search; vectors later",
    "model": false
   }
  ]
 },
 {
  "id": 10,
  "name": "Personal Finance and Expense Tracker",
  "tier": 5,
  "phase": 3,
  "helpers": [
   {
    "id": "import",
    "does": "parse and dedupe statements",
    "model": false
   },
   {
    "id": "categorise",
    "does": "rules, user corrections",
    "model": false
   },
   {
    "id": "budget",
    "does": "spend against limits",
    "model": false
   },
   {
    "id": "subscriptions",
    "does": "recurring charges",
    "model": false
   }
  ]
 },
 {
  "id": 11,
  "name": "Focus, Health and Burnout Guard",
  "tier": 5,
  "phase": 3,
  "helpers": [
   {
    "id": "checkin",
    "does": "sleep, energy, stress entry",
    "model": false
   },
   {
    "id": "focus",
    "does": "focus timer and log",
    "model": false
   },
   {
    "id": "load",
    "does": "workload against stated limits",
    "model": false
   },
   {
    "id": "recovery",
    "does": "propose rest blocks",
    "model": false
   }
  ]
 },
 {
  "id": 12,
  "name": "Networking and Personal Brand",
  "tier": 4,
  "phase": 3,
  "helpers": [
   {
    "id": "contacts",
    "does": "follow-up reminders",
    "model": false
   },
   {
    "id": "ideas",
    "does": "post topics from real activity",
    "model": false
   },
   {
    "id": "draft",
    "does": "post draft",
    "model": true
   },
   {
    "id": "publish",
    "does": "publish the approved text only",
    "model": false
   }
  ]
 },
 {
  "id": 13,
  "name": "Resume, Portfolio and Interview Prep",
  "tier": 4,
  "phase": 3,
  "helpers": [
   {
    "id": "resume",
    "does": "tailor from verified facts only",
    "model": true
   },
   {
    "id": "portfolio",
    "does": "projects missing from portfolio",
    "model": false
   },
   {
    "id": "prep",
    "does": "preparation plan and questions",
    "model": true
   },
   {
    "id": "evaluate",
    "does": "feedback on mock answers",
    "model": true
   }
  ]
 },
 {
  "id": 14,
  "name": "Code Quality, DevOps and Repo Guardian",
  "tier": 3,
  "phase": 3,
  "helpers": [
   {
    "id": "ci",
    "does": "failed builds",
    "model": false
   },
   {
    "id": "secrets",
    "does": "pattern and entropy scan",
    "model": false
   },
   {
    "id": "dependencies",
    "does": "known vulnerable packages",
    "model": false
   },
   {
    "id": "quality",
    "does": "lint and complexity report",
    "model": false
   }
  ]
 },
 {
  "id": 15,
  "name": "Research, AI and Tech News Radar",
  "tier": 3,
  "phase": 3,
  "helpers": [
   {
    "id": "collect",
    "does": "fetch sources",
    "model": false
   },
   {
    "id": "dedupe",
    "does": "cluster repeats",
    "model": false
   },
   {
    "id": "relevance",
    "does": "keyword scoring",
    "model": false
   },
   {
    "id": "synthesise",
    "does": "brief with source links",
    "model": true
   }
  ]
 },
 {
  "id": 16,
  "name": "Hackathon and Sprint Coordinator",
  "tier": 3,
  "phase": 3,
  "helpers": [
   {
    "id": "discover",
    "does": "upcoming hackathons",
    "model": false
   },
   {
    "id": "register",
    "does": "registration deadlines",
    "model": false
   },
   {
    "id": "sprint",
    "does": "time-boxed plan",
    "model": false
   },
   {
    "id": "submission",
    "does": "checklist and deadline",
    "model": false
   }
  ]
 },
 {
  "id": 17,
  "name": "Security, Privacy and Digital Hygiene",
  "tier": 5,
  "phase": 3,
  "helpers": [
   {
    "id": "alerts",
    "does": "raise and track alerts",
    "model": false
   },
   {
    "id": "tokens",
    "does": "scopes, age, expiry",
    "model": false
   },
   {
    "id": "retention",
    "does": "purge under policy",
    "model": false
   },
   {
    "id": "response",
    "does": "rotation steps; revocation needs approval",
    "model": false
   }
  ]
 },
 {
  "id": 18,
  "name": "Reading and Deep-Learning Curator",
  "tier": 2,
  "phase": 2,
  "helpers": [
   {
    "id": "collect",
    "does": "fetch chosen feeds",
    "model": false
   },
   {
    "id": "rank",
    "does": "score by interests and length",
    "model": false
   },
   {
    "id": "summarise",
    "does": "summary of untrusted text",
    "model": true
   },
   {
    "id": "queue",
    "does": "fit reading into free time",
    "model": false
   }
  ]
 },
 {
  "id": 19,
  "name": "Cloud, Quota and Environment Monitor",
  "tier": 5,
  "phase": 3,
  "helpers": [
   {
    "id": "quota",
    "does": "API limits remaining",
    "model": false
   },
   {
    "id": "spend",
    "does": "cost against budgets",
    "model": false
   },
   {
    "id": "host",
    "does": "disk, memory, service health",
    "model": false
   },
   {
    "id": "backup",
    "does": "backup age and restore checks",
    "model": false
   }
  ]
 },
 {
  "id": 20,
  "name": "Weekly Strategist and OKR Alignment",
  "tier": 1,
  "phase": 2,
  "helpers": [
   {
    "id": "rollup",
    "does": "week's facts from all pods",
    "model": false
   },
   {
    "id": "okr_progress",
    "does": "progress from linked tasks",
    "model": false
   },
   {
    "id": "alignment",
    "does": "time spent against objectives",
    "model": false
   },
   {
    "id": "plan",
    "does": "draft next week's priorities",
    "model": true
   }
  ]
 }
];
