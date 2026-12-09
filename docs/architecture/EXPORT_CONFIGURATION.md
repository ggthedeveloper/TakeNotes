# Export Configuration Reference (`ExportConfiguration`)

Defined in `backend/app/exports/schemas.py` and mirrored in `frontend/src/types/api.ts`.

| Field | Type / Values | Default | Description |
|---|---|---|---|
| `document_id` | UUID | Required | Target completed Phase 4 `NotesDocument` ID |
| `format` | `pdf \| handwritten_pdf \| html \| markdown \| txt \| png \| svg` | `pdf` | Output delivery format |
| `theme` | `academic \| minimal \| modern \| exam_notes \| textbook \| research_notes` | `academic` | Professional PDF palette & visual style |
| `page_size` | `A4 \| A5 \| Letter \| Legal \| custom` | `A4` | Physical page size |
| `orientation` | `portrait \| landscape` | `portrait` | Page orientation |
| `custom_width_mm` | float (`80.0`–`500.0`) | `210.0` | Custom page width in mm |
| `custom_height_mm` | float (`80.0`–`700.0`) | `297.0` | Custom page height in mm |
| `margins` | `{ top, right, bottom, left }` (`5.0`–`60.0` mm) | `20, 18, 20, 20` | PDF margins in millimeters |
| `language` | `en \| hi \| hinglish` | `en` | Notes language & Devanagari font routing |
| `handwriting_profile_id` | UUID \| `null` | `null` | Custom user font profile for handwritten exports |
| `ready_made_font_id` | string | `neat_student` | Ready-made handwriting font when no custom profile is chosen |
| `pen_color` | `blue_ballpoint \| black_ink \| red_pen \| green_pen \| custom` | `blue_ballpoint` | Ink color for handwritten PDF/PNG |
| `notebook_style` | `ruled \| plain \| grid \| dotted \| custom` | `ruled` | Paper background for handwritten rendering |
| `dpi` | int (`96`–`300`) | `150` | Output pixel density for PNG page exports |
| `include_cover` | bool | `true` | Include cover page in Professional PDF |
| `include_toc` | bool | `true` | Include Table of Contents |
| `include_page_numbers` | bool | `true` | Render running page numbers (`Page X of Y`) |
| `section_numbering` | bool | `true` | Prefix numbered section indices |
| `include_source_references` | bool | `true` | Include timestamp citations |
| `include_formula_sheet` | bool | `true` | Append Consolidated Formula Sheet |
| `include_glossary` | bool | `true` | Append Key Terms Glossary |
| `watermark_text` | string \| `null` | `null` | Optional subtle diagonal watermark |
| `selected_sections` | `string[]` | `[]` | Optional subset of `section_id`s (empty = all sections) |
| `playlist_separate_lectures` | bool | `false` | Bundle combined + per-lecture PDFs into a ZIP |
