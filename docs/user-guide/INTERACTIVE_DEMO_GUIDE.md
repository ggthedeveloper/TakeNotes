# Interactive Demo Guide — TakeNotes

TakeNotes includes a **₹0, 100% offline Interactive Demo & Product Showcase** (`/demo`) built directly on top of the Phase 8.2 deterministic Linear Algebra demo course and the Phase 8.3 provider-independent engine.

---

## 1. Entry Points

Users can open or launch **Explore TakeNotes** from four places without needing API keys or external services:

| Entry Point | Route / Component | Behavior |
| --- | --- | --- |
| **Welcome Screen** | `/welcome` → **Start Interactive Walkthrough** | Initializes an isolated guest demo session (or existing user's demo course) and opens Step 1 of `/demo`. |
| **Dashboard Showcase Card** | `/dashboard` → **Explore TakeNotes** card | Launches the walkthrough from the authenticated user's dashboard without altering real projects. |
| **Demo Project Overview** | `/projects/:id` (`is_demo = true`) → **Start Interactive Walkthrough** | Enters the walkthrough directly from the seeded Linear Algebra course card. |
| **App Navigation** | Sidebar → **Interactive Demo** (`/demo`) | Opens the interactive showcase directly (or shows the offline launcher for unauthenticated guests). |

---

## 2. Deterministic Demo Fixtures & Labeling

All sample transcripts, analyses, study notes, and handwriting labels are explicitly identified as offline fixtures rather than live external AI output:

- **Course Title**: `Linear Algebra — Complete Lecture Series` (`is_demo = true`, `demo_key = linear_algebra_complete_series`)
- **Sample Lectures**:
  1. **Lecture 1**: *Vector Spaces, Subspaces, Linear Independence & Basis* (`36:40`, `2200s`)
  2. **Lecture 2**: *Eigenvalues, Eigenvectors, Characteristic Equation & Matrix Transformations* (`46:00`, `2760s`)
- **Provider Attribution**: Pre-computed analyses and notes carry `provider = "demo_fixture"` and `model = "deterministic-offline-v1"`, plus persistent **`DEMO`**, **`SAMPLE CONTENT`**, and **`Deterministic Local Fixtures`** notices.
- **Handwriting Transparency**: Bundled fonts (`Neat Student`, `Academic Cursive`, `Exam Revision`, etc.) carry **`Sample Style`** badges; TakeNotes never fabricates a fake personal handwriting identity.

---

## 3. Data Isolation & Real-Workspace Safety

- **No Mixed Data**: Real user projects (`is_demo = false`) live alongside the demo course cleanly. Creating a real project via **Create Real Project** never touches or resets demo fixtures, and exiting `/demo` never triggers automatic resets.
- **Per-User Ownership**: Demo transcripts, analyses, notes, handwritten renders, and Document Studio exports are owned by the signed-in user or isolated guest demo user (`demo.<suffix>@demo.example.com`) and enforce HTTP `403` isolation across accounts.
- **Zero External Assets or Network Calls**: External Google Font links were removed from `frontend/index.html`, no YouTube embeds are loaded offline, and all renders/exports run locally in the FastAPI backend.

---

## 4. Supported Export Showcase Formats

Using the existing Document Studio endpoints (`/api/v1/exports/preview`, `/api/v1/exports`, `/api/v1/exports/{id}/download`), the interactive demo renders live previews and real downloadable files for all 7 formats:

1. **Professional PDF (`.pdf`)**
2. **Handwritten PDF (`.pdf`)**
3. **PNG Page Images (`.png` / `.zip`)**
4. **Interactive HTML (`.html`)**
5. **Markdown (`.md`)**
6. **Plain Text (`.txt`)**
7. **Vector SVG (`.svg` / `.zip`)**
