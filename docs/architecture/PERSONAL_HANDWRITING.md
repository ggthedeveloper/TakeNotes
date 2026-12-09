# My Handwriting Workflow (`MY HANDWRITING`)

## 1. Sample Template Generation (`app/handwriting/templates.py`)

Downloadable A4 printable PDF sheets (`GET /api/v1/handwriting/templates/{language}`):
- **English (`en`)**: Uppercase `A–Z`, lowercase `a–z`, digits `0–9`, punctuation (`. , ! ? : ; ' " - ( ) /`), and common operators/math symbols (`+ = * < > % ^ π ∑ √`).
- **Hindi Devanagari (`hi`)**: Vowels (`अ–अः`), consonants (`क–ह`), Devanagari digits (`०–९`), punctuation (`।`), and common operators.
- **Hinglish (`hinglish`)**: Combined English + Devanagari sample pages.
- Every template prints four corner fiducial registration squares and dashed baseline guides inside each writing box.

## 2. Sample Upload & Quality Validation (`app/handwriting/extractor.py`)

- Supports PNG, JPEG, and multi-page PDF uploads (decoded via `pypdfium2` at 2.2x scale).
- Validates file signatures (magic bytes), enforces upload size limits (`MAX_HANDWRITING_SAMPLE_BYTES`), applies EXIF orientation correction, checks minimum resolution (`600x750`), and computes **Variance of Laplacian** sharpness and contrast percentiles—rejecting blurry, corrupted, low-contrast, or empty uploads cleanly.
- Normalizes uneven lighting via background illumination division, deskews small page tilt, detects corner registration squares, and segments foreground ink strokes per grid cell via `cv2.connectedComponentsWithStats`.

## 3. Character Review & Approval

- Extracted glyph bitmaps are saved at `128x128` px with confidence scores and suggested characters.
- Users inspect and correct mappings via `/handwriting` (`PATCH /api/v1/handwriting/glyphs/{glyph_id}`) before compiling and approving their personal font (`PATCH /api/v1/handwriting/profiles/{profile_id}`).
