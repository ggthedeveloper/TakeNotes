# TakeNotes — 3 to 5 Minute Live Product Demonstration Script

This script walks reviewers, recruiters, or interviewers through the complete TakeNotes workflow in **3–5 minutes** strictly **offline at ₹0 cost** using local SQLite, manual transcript ingestion, Mock AI adapters, the built-in Linear Algebra demo course, HarfBuzz handwriting synthesis, and local ZIP backup verification.

**Prerequisites:** Start the application from the repository root with `./start.sh` and open `http://localhost:5173` in Chrome in Light Mode. Keep a sample `.srt` file (English + Hindi + inline LaTeX equations) ready, or copy the sample text in Step 4.

---

## Demo Flow Overview (~4 Minutes)

| Time | Step | Route | Core Concept Demonstrated |
| :--- | :--- | :--- | :--- |
| `0:00–0:25` | 1. Intro & Problem | `/` | Pedagogical fidelity vs. shallow summarizers |
| `0:25–0:45` | 2. Workspace Dashboard | `/dashboard` | Offline-first SQLite workspace & Demo isolation |
| `0:45–1:15` | 3. Create Course + Multilingual Transcript | `/create` | Offline `.srt`/`.vtt`/`.txt` ingestion & upload security |
| `1:15–1:45` | 4. Transcript & Lecture Understanding | `/sources/:id` | Script preprocessing, chunking & timestamp traceability |
| `1:45–2:25` | 5. Structured Notes, KaTeX & Diagrams | `/notes/:id` & `/demo` | Multi-pass notes, KaTeX (`trust: false`) & React SVG Mermaid |
| `2:25–2:55` | 6. Handwriting Customization | `/handwriting` | HarfBuzz `Deva`/`Latn` shaping & personalized TTF synthesis |
| `2:55–3:25` | 7. Document Studio Exports | `/studio` | Multi-format PDF / Handwritten PDF / HTML / SVG rendering |
| `3:25–4:00` | 8. AI Providers & Local Backup | `/settings` | macOS Keychain secret isolation & WAL-safe SQLite backups |

---

## Step-by-Step Script

### Step 1 — Introduce TakeNotes and Problem Statement (`0:00–0:25`)
- **What to show:** Landing page (`/`) or Overview hero.
- **What to say:**  
  *"Generic video summarizers strip away derivations and scramble a professor's teaching order. TakeNotes turns lectures, playlists, and transcripts into teaching-faithful structured study notes, customizable handwritten pages, and offline-ready documents — running completely locally on macOS at zero API cost."*
- **Technical concept:** Local-first FastAPI + React/Vite architecture with opt-in external AI adapters.

### Step 2 — Open the Dashboard (`0:25–0:45`)
- **What to show:** Sign in (or register a fresh local account) and land on `/dashboard`. Point out the **Active Engine** indicator (`mock`), existing **Linear Algebra — Complete Lecture Series `[DEMO]`** project, and **Create New Notes** CTA.
- **What to say:**  
  *"Out of the box, TakeNotes runs in offline Mock / Demo mode with SQLite WAL persistence. Notice that demo projects are explicitly badged and isolated so users can explore everything safely without contaminating their own study workspaces."*
- **Technical concept:** Per-user JWT ownership isolation, SQLite WAL persistence, and non-destructive demo seeding.

### Step 3 — Create a Study Course & Upload a Multilingual Transcript (`0:45–1:15`)
- **What to show:** Navigate to `/create`, click the **Manual Transcript (Offline)** tab, create a new project (`"Differential Equations & Hindi Notes"`), set language to **Hinglish**, and upload a sample `.srt` (or paste English + Hindi Devanagari + LaTeX equations such as `$\det(A - \lambda I) = 0$`). Submit to open `/sources/:id`.
- **What to say:**  
  *"While TakeNotes supports YouTube URLs when a server-side Data API key is configured, real classrooms often provide captions, lecture transcripts, or multilingual Hinglish explanations offline. Notice we can create a full course and ingest SRT, VTT, or plain text directly with zero external API calls."*
- **Technical concept:** Graceful offline fallback (`HTTP 503` without YouTube key → Manual Transcript tab), UTF-8 and binary/magic-byte upload validation, and SQLAlchemy transaction persistence.

### Step 4 — Demonstrate Transcript Viewer & Lecture Understanding (`1:15–1:45`)
- **What to show:** On `/sources/:id`, expand the timestamped transcript cues (`00:01`, `00:15`, `00:31`), then click **Analyze Lecture** (using Mock provider). Once complete, switch tabs across **Overview & Sequence**, **Topics**, and **Equations & Points**.
- **What to say:**  
  *"Before generating notes, the pipeline runs language detection across English, Hindi, and Hinglish, chunks along token boundaries, and extracts topics, definitions, and formulas anchored back to exact transcript timestamps."*
- **Technical concept:** Pydantic v2 schema validation, token-aware overlapping chunking, and timestamp reference traceability.

### Step 5 — Generate Notes & Showcase Equations + Diagrams (`1:45–2:25`)
- **What to show:** Click **Generate Structured Notes** (`detailed` mode) to open `/notes/:id`. Point out crisp inline KaTeX formulas (`Av = \lambda v`, `det(A - \lambda I) = 0`) alongside Hindi text, show **Versions (1)** & **Coverage (100%)**, and jump briefly to `/demo` (Walkthrough Step 5: **Notes & Compare**) to show a side-by-side Transcript vs. Structured Study Notes view with a **Mermaid SVG flowchart** (`View Source` / `View Diagram` toggle).
- **What to say:**  
  *"In Read Mode, equations render offline via locally bundled KaTeX with `trust: false` to block unsafe markup, while Mermaid diagrams render via declarative React SVG elements with instant source fallback — plus immutable version history whenever a student edits their notes."*
- **Technical concept:** XSS-safe KaTeX & React `<svg>` rendering (no unsafe `dangerouslySetInnerHTML` for diagrams), deterministic demo fixtures, and optimistic version concurrency control.

### Step 6 — Show Handwriting Customization (`2:25–2:55`)
- **What to show:** Open `/handwriting`. Highlight the 6 license-verified bundled fonts (`Neat Student`, `Organized Academic (Kalam)` with `1027` glyphs and `Devanagari` support, etc.) and mention the downloadable glyph sheets for compiling personalized `.ttf` fonts.
- **What to say:**  
  *"TakeNotes renders authentic handwritten study notebooks. Because naive font drawing breaks Hindi matras and conjuncts, we integrated script segmentation and HarfBuzz `Deva` shaping with cluster-locked vertical variation so Devanagari short-i vowels and subscripts stay anchored to base consonants."*
- **Technical concept:** `uharfbuzz` script segmentation (`Deva` vs `Latn`), FreeType (`FT2Font`) bitmap compositing, and `fonttools` TTF generation.

### Step 7 — Export Multi-Format Documents (`2:55–3:25`)
- **What to show:** Open `/studio`, select the generated notes document, pick **Handwritten PDF** + **Organized Academic (Kalam)**, and click **Preview Output** to render a ruled notebook preview page on the right pane. Highlight the 7 export tiles (`Professional PDF`, `Handwritten PDF`, `Interactive HTML`, `Markdown`, `Plain Text`, `PNG`, `Vector SVG`).
- **What to say:**  
  *"From Document Studio, students can preview and export seven formats locally — print-ready ReportLab PDFs with TOCs, ruled handwritten PDFs/PNGs, standalone offline HTML with client-side search, Markdown, TXT, and vector SVG."*
- **Technical concept:** Unified export job lifecycle with SHA-256 verification and ownership-protected private file downloads.

### Step 8 — Local AI Provider Isolation & Backup Verification (`3:25–4:00`)
- **What to show:** Open `/settings`. Point out **macOS Keychain Protected** on **AI Providers** (no stored keys shown or saved in SQLite), then scroll to **Backup & Recovery**, click **Create Backup**, and click **Verify** to display `PASSED ALL CHECKS` (`ZIP & Checksums verified`, `SQLite & FK Checks: OK`, `Secrets Excluded: Confirmed`).
- **What to say:**  
  *"Optional external API keys go strictly into macOS Keychain via `/usr/bin/security` stdin — never SQLite or browser storage. Finally, Backup & Recovery builds a WAL-consistent SQLite snapshot via `sqlite3.Connection.backup()`, verifies every SHA-256 checksum and foreign key, confirms zero secrets are included, and creates an automatic pre-restore safety snapshot before restoring."*
- **Technical concept:** Defense-in-depth secret management (`SecretStr`, Keychain CLI stdin, `SecretRedactingFilter`) and ACID-safe SQLite Online Backup API + staged restoration.
