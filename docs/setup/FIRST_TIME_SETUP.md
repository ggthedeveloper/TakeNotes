# TakeNotes — First-Time Setup Guide

TakeNotes runs completely locally on macOS at **₹0 external cost** using SQLite, FastAPI, React/Vite, and deterministic local rendering and demo engines.

## 1. Starting the Application

From the project root:

```bash
./start.sh
```

Then open `http://localhost:5173/welcome` (or click **Get Started** / **Explore Demo** from `http://localhost:5173/`).

## 2. Welcome Screen (`/welcome`)

The Welcome screen highlights core capabilities:
- YouTube lecture and playlist workflows
- Transcript processing (`.srt` / `.vtt` / local fixtures)
- AI-powered lecture understanding (structured topics, concepts, equations, worked examples)
- Topic-wise notes generation
- Personalized handwriting synthesis & ready-made notebook styles
- Professional PDF, Handwritten PDF, HTML, Markdown, TXT, PNG, and SVG exports
- Multilingual support across **English (`en`)**, **Hindi (`hi`)**, and **Hinglish (`hinglish`)**

Choose either:
- **Get Started:** Creates a local account and launches the 4-step Setup Wizard (`/onboarding`).
- **Explore Demo:** Seeds an isolated offline **Linear Algebra — Complete Lecture Series** demo project and opens it immediately.

## 3. Four-Step Setup Wizard (`/onboarding`)

1. **Step 1 — Introduction:** Explains offline demo vs. external AI workflows.
2. **Step 2 — AI Provider Configuration:** Displays server-side provider status (`Configured` / `Key Missing` and `Not Tested` — stored API secrets are never displayed). You can click **Skip for Now** or **Continue** without any API key.
3. **Step 3 — Language Preferences:** Select **English**, **Hindi**, or **Hinglish** as your default study language (`users.preferred_language`).
4. **Step 4 — Completion:** Persists onboarding completion (`users.onboarding_status = "completed"`) and gives direct actions to **Open Dashboard**, **Explore Demo Project**, or **Configure AI Later**.

## 4. Reopening or Resuming Setup

Once completed or skipped, onboarding does **not** interrupt subsequent logins or page reloads.
- If you skipped mid-way, reopening `/onboarding` resumes from your saved step.
- To revisit onboarding or change your preferred study language later, go to **Settings** (`/settings`) &rarr; **Onboarding & Offline Demo** &rarr; **Open Setup Wizard**.
