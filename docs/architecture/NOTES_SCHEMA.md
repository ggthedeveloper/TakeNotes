# Notes Document Schema Reference (`app/notes/schemas.py`)

## Root Model: `LectureNotesDocument`

| Field | Type | Description |
| --- | --- | --- |
| `document_id` | `str \| null` | Database `NotesDocument.id` UUID string |
| `title` / `subtitle` | `str` | Document title and subject/topic subtitle |
| `generation_mode` | `NotesGenerationMode` | `professor`, `detailed`, `beginner`, `exam`, `revision`, `custom` |
| `language` | `OutputLanguage` | `en`, `hi`, `hinglish` |
| `scope` | `"lecture" \| "playlist"` | Single-lecture or ordered playlist synthesis |
| `overview` | `str` | Introductory lecture or playlist summary |
| `learning_objectives` | `list[str]` | Extracted learning objectives |
| `table_of_contents` | `list[TableOfContentsItem]` | Timestamp-linked section index |
| `sections` | `list[NotesSection]` | Ordered teaching sections with `subsections` and `blocks` |
| `formula_sheet` | `list[FormulaSheetEntry]` | Consolidated formulas with verification status |
| `glossary` | `list[GlossaryEntry]` | Deduplicated terminology definitions |
| `exam_checklist` | `list[str]` | Exam-ready topic/formula checkpoints |
| `quick_revision_summary` | `list[str]` | High-yield key conclusions and lecturer emphases |
| `coverage_report` | `NotesCoverageReport` | Coverage, reference, duplicate, and math audit metrics |

## Supported `ContentBlockType` Variants

`heading`, `paragraph`, `bullet_list`, `numbered_list`, `definition`, `equation`, `derivation`, `example`, `solved_problem`, `comparison_table`, `diagram_spec`, `professor_observation`, `callout`, `summary_box`, `revision_flashcard`.

Each block optionally carries `source_references` linking back to Phase 2 transcript segment IDs and `[start_time, end_time]` timestamps, plus `verification_status` (`verified`, `unverified`, `incomplete`, `conflict`) for mathematical blocks.
