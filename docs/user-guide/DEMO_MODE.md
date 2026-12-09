# TakeNotes — Offline Demo Mode Guide

Offline Demo Mode lets you explore TakeNotes end-to-end with zero internet API calls, zero API keys, and zero external cost (**₹0**).

## 1. Included Course Fixtures

The demo workspace seeds **Linear Algebra — Complete Lecture Series** (`is_demo = true`, marked with a **`DEMO`** badge):

- **Lecture 1: Vector Spaces, Subspaces, Linear Independence & Basis**
  - Timestamped transcript segments (`demo_fixture`)
  - Structured analysis (topics, concepts, definitions, equations, comparisons, worked examples)
  - Detailed notes with LaTeX equations, worked solutions, Mermaid diagram (`Vector Space V -> Subspace -> Linear Independence -> Basis`), comparison table, flashcards, formula sheet, and glossary
- **Lecture 2: Eigenvalues, Eigenvectors, Characteristic Equation & Matrix Transformations**
  - Timestamped transcript segments (`demo_fixture`)
  - Structured analysis & cross-lecture prerequisite graph (`PlaylistAnalysis`) linking Lecture 1 subspaces to Lecture 2 eigenspaces
  - Professor-style notes, characteristic equation derivation, $2\times 2$ worked example (`[[4, 1], [2, 3]]`), Mermaid pipeline diagram, flashcards, formula sheet, and glossary
- **Combined Linear Algebra Study Pack** (`scope = "playlist"`) covering both lectures

> **Transparency Notice:** Demo transcripts, analyses, and notes are generated from **deterministic local fixtures** (`provider = "demo_fixture"`, `model = "deterministic-offline-v1"`). They are **not** processed by a live external AI model.

## 2. Supported Offline Demo Workflow

Inside the Demo Project (`/projects/:demoId`), you can explore:

1. **Transcript & Analysis (`/sources/:sourceId`):** View both lectures, timestamped transcript lines, and structured concept/equation tabs.
2. **Notes Studio (`/notes/:documentId`):** Read structured notes, reveal flashcards, edit blocks with version history, and preview **Handwritten View** pages directly in the browser.
3. **Document Studio (`/studio?documentId=...`):**
   - Live preview (`Interactive HTML`, `Professional PDF`, `Handwritten PDF`, `Markdown`, `TXT`, `PNG`, `SVG`)
   - Generate and download real `.pdf`, handwritten `.pdf`, `.html`, `.md`, `.txt`, `.png`, and `.svg` files offline.

## 3. Data Isolation & Safe Reset

- **Idempotent Seeding:** Clicking **Explore Demo** repeatedly does not create duplicate demo projects.
- **User Ownership:** Demo projects belong strictly to the authenticated user (`project.user_id == current_user.id`) or an isolated guest demo session created by `POST /api/v1/demo/session`. Other users cannot access them (`403 Forbidden`).
- **Real Projects Protected:** Demo projects carry `is_demo = true`. Running **Reset Demo** (requires clicking **Confirm Reset Demo**) deletes and re-seeds **only** `is_demo = true` data and demo-linked exports for your account — real user projects (`is_demo = false`) are never modified or deleted.
