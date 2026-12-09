# Interactive Walkthrough Reference (`Explore TakeNotes`)

**Title:** Explore TakeNotes  
**Summary:** See how a lecture becomes structured study notes, personalized handwritten pages and exportable documents.

---

## 1. The 9-Step Walkthrough Flow (`/demo`)

Users can step sequentially with **Previous** / **Next Step**, jump directly via the **Walkthrough Steps** strip, navigate with `ArrowLeft` / `ArrowRight` keyboard shortcuts (when focus is outside form inputs), or click **Skip Walkthrough** / **Restart Walkthrough** at any time.

| Step | Label | What Users Can Interact With |
| --- | --- | --- |
| **1** | **Introduction** | Pipeline overview (`Transcript → Understanding → Study Notes → Handwriting → 7 Exports`) and deterministic offline disclaimer. |
| **2** | **Select Sample Lecture** | Switch between Lecture 1 and Lecture 2 (`SAMPLE CONTENT`) and scrub segments using the offline lecture player card (**Previous Segment** / **Next Segment** + timeline pills). |
| **3** | **Timestamped Transcript** | Search spoken transcript text, jump via topic navigation chips, highlight active segments, and view linked definitions & equations. |
| **4** | **Lecture Understanding** | Explore extracted topic sequences, concepts, worked examples, verified equations, and **Playlist-Level Knowledge Synthesis**. |
| **5** | **Notes & Comparison** | Side-by-side (desktop) / tabbed (mobile) comparison of **Original Transcript** vs **Structured Study Notes** (single lecture or combined course pack), including flashcards, diagrams, and timestamp links. |
| **6** | **Handwriting Showcase** | Inspect license-verified ready-made **Sample Styles** alongside **Professional Digital View** vs live **Handwritten Notebook Renderer** (`ruled`, `plain`, `grid`, `dotted`) generating genuine PNG pages and PDFs. |
| **7** | **Document Studio** | Overview matrix of all 7 export formats with a shortcut to open the full Document Studio (`/studio?documentId=...`). |
| **8** | **Preview & Exports** | Select any of the 7 formats (`pdf`, `handwritten_pdf`, `png`, `html`, `markdown`, `txt`, `svg`), run live **Preview Format**, generate real exports, and trigger authenticated file **Download** (`Content-Disposition` verified). |
| **9** | **Finish & Explore** | Clear completion state with actions to **Create Real Project**, **Explore Features Independently**, **Restart Walkthrough**, **Return to Demo Overview**, **Open Document Studio**, or **Configure AI Providers**. |

---

## 2. Skip, Resume & Independent Mode Behavior

- **Non-Intrusive State Persistence**: Progress (`step`, `status`, `selectedLectureIndex`) is saved locally per user scope under `lecturenote.demo_walkthrough.v1` in browser `localStorage` (non-secret UI metadata only).
- **Skipping**: Clicking **Skip Walkthrough** transitions to **Explore Features Independently** (5 tabs: *Lecture Player & Transcript*, *Lecture Understanding*, *Transcript vs Notes & Synthesis*, *Handwriting Showcase*, *7-Format Exports*) and reveals a **Resume Walkthrough (Step N)** button in the header.
- **No Forced Tour Loops**: Returning to `/demo` after skipping respects the skipped state instead of forcing Step 1 automatically. Clicking **Start Interactive Walkthrough** or **Restart** explicitly re-enters the guided flow.
