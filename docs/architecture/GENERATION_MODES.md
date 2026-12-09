# Notes Generation Modes & Output Languages

## Six Generation Modes (`NotesGenerationMode`)

| Mode | Focus | Behavior |
| --- | --- | --- |
| `professor` | Teaching Fidelity | Preserves original teaching sequence, professor explanations, worked derivations, observations, and concept relationships without textbook reorganization. |
| `detailed` | Comprehensive Study | Produces full definitions, step-by-step explanations, equations, derivations, solved problems, comparison tables, and grounded diagrams. |
| `beginner` | Accessibility | Introduces concepts step-by-step with intuitive callouts and clearer breakdowns of technical terms while retaining mathematical correctness. |
| `exam` | High-Yield Prep | Highlights exam tips, key formulas, common pitfalls, solved problems, comparisons, and formula checklists. |
| `revision` | Rapid Review | Condenses sections into compact summary boxes, key takeaway bullets, and interactive `revision_flashcard` blocks. |
| `custom` | User-Directed | Accepts `CustomGenerationOptions`: `tone`, `depth`, `focus_topics`, `custom_instructions`, and block-type toggles (`include_analogies`, `include_derivations`, `include_examples`, `include_solved_problems`, `include_diagrams`, `include_flashcards`). |

## Output Languages (`OutputLanguage`)

- `en` — Academic English.
- `hi` — Hindi (Devanagari framing with mathematical expressions and standard technical symbols intact).
- `hinglish` — Natural Romanized Hindi explanations while preserving exact English technical terms, definitions, and mathematical notation.
