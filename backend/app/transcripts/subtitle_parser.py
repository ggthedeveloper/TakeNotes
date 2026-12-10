"""Strict SRT and WebVTT subtitle parsers and transcript formatters."""

import re

from app.core.exceptions import BadRequestError
from app.transcripts.contracts import TranscriptSegmentContract

_SRT_TIMESTAMP_RE = re.compile(
    r"^\s*(?P<h>\d{1,2}):(?P<m>[0-5]\d):(?P<s>[0-5]\d),(?P<ms>\d{3})\s*$"
)
_VTT_TIMESTAMP_RE = re.compile(
    r"^\s*(?:(?P<h>\d{1,2}):)?(?P<m>[0-5]\d):(?P<s>[0-5]\d)\.(?P<ms>\d{3})\s*$"
)
_TAG_RE = re.compile(r"<[^>]+>")


def _to_seconds(hours: str | None, minutes: str, seconds: str, millis: str) -> float:
    h = int(hours or 0)
    m = int(minutes)
    s = int(seconds)
    ms = int(millis)
    return round(h * 3600 + m * 60 + s + ms / 1000.0, 3)


def _clean_cue_text(lines: list[str]) -> str:
    joined = " ".join(line.strip() for line in lines if line.strip())
    stripped = _TAG_RE.sub("", joined)
    return re.sub(r"\s+", " ", stripped).strip()


def _parse_time_range(line: str, *, fmt: str) -> tuple[float, float]:
    if "-->" not in line:
        raise BadRequestError(f"Malformed {fmt.upper()} timestamp range.")
    left, right_raw = line.split("-->", 1)
    # VTT cues may include positioning settings after the end timestamp (e.g., align:start)
    right = (
        right_raw.strip().split()[0]
        if fmt == "vtt" and right_raw.strip()
        else right_raw.strip()
    )

    pattern = _SRT_TIMESTAMP_RE if fmt == "srt" else _VTT_TIMESTAMP_RE
    m_start = pattern.match(left.strip())
    m_end = pattern.match(right)
    if not m_start or not m_end:
        raise BadRequestError(f"Invalid {fmt.upper()} timestamp format in cue: '{line.strip()}'.")

    start_sec = _to_seconds(
        m_start.group("h"), m_start.group("m"), m_start.group("s"), m_start.group("ms")
    )
    end_sec = _to_seconds(
        m_end.group("h"), m_end.group("m"), m_end.group("s"), m_end.group("ms")
    )
    if end_sec < start_sec:
        raise BadRequestError(
            f"Invalid {fmt.upper()} cue timestamps: "
            f"end_time ({end_sec}) precedes start_time ({start_sec})."
        )
    return start_sec, end_sec


def parse_srt(content: str) -> list[TranscriptSegmentContract]:
    """Parse and validate an SRT subtitle document into ordered segments."""
    normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        raise BadRequestError("Uploaded SRT file is empty.")

    blocks = re.split(r"\n{2,}", normalized)
    segments: list[TranscriptSegmentContract] = []

    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue

        idx = 0
        if lines[0].strip().isdigit():
            idx = 1
        if idx >= len(lines) or "-->" not in lines[idx]:
            raise BadRequestError("Malformed SRT block: missing timestamp line.")

        start_sec, end_sec = _parse_time_range(lines[idx], fmt="srt")
        text = _clean_cue_text(lines[idx + 1 :])
        if not text:
            continue

        segments.append(
            TranscriptSegmentContract(
                sequence_number=len(segments) + 1,
                start_time=start_sec,
                end_time=end_sec,
                text=text,
            )
        )

    if not segments:
        raise BadRequestError("No valid subtitle cues found in uploaded SRT file.")
    return segments


def parse_vtt(content: str) -> list[TranscriptSegmentContract]:
    """Parse and validate a WebVTT subtitle document into ordered segments."""
    normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        raise BadRequestError("Uploaded VTT file is empty.")

    blocks = re.split(r"\n{2,}", normalized)
    first_line = blocks[0].splitlines()[0].strip() if blocks else ""
    if not first_line.startswith("WEBVTT"):
        raise BadRequestError("Invalid WebVTT file: missing 'WEBVTT' header.")

    segments: list[TranscriptSegmentContract] = []
    for block in blocks[1:]:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        header_upper = lines[0].strip().upper()
        if header_upper.startswith(("NOTE", "STYLE", "REGION")):
            continue

        ts_idx = 0
        if "-->" not in lines[0]:
            if len(lines) >= 2 and "-->" in lines[1]:
                ts_idx = 1
            else:
                raise BadRequestError("Malformed WebVTT cue block: missing timestamp line.")

        start_sec, end_sec = _parse_time_range(lines[ts_idx], fmt="vtt")
        text = _clean_cue_text(lines[ts_idx + 1 :])
        if not text:
            continue

        segments.append(
            TranscriptSegmentContract(
                sequence_number=len(segments) + 1,
                start_time=start_sec,
                end_time=end_sec,
                text=text,
            )
        )

    if not segments:
        raise BadRequestError("No valid subtitle cues found in uploaded VTT file.")
    return segments


def parse_plain_text_transcript(content: str) -> list[TranscriptSegmentContract]:
    """Segment plain-text lecture transcripts cleanly into ordered timed cues."""
    normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        raise BadRequestError("Manual transcript text cannot be empty.")

    raw_chunks: list[str] = []
    for raw_line in normalized.split("\n"):
        cleaned = re.sub(r"\s+", " ", raw_line).strip()
        if not cleaned:
            continue
        words = cleaned.split(" ")
        if len(words) <= 45:
            raw_chunks.append(cleaned)
        else:
            for idx in range(0, len(words), 40):
                raw_chunks.append(" ".join(words[idx : idx + 40]))

    if not raw_chunks:
        raise BadRequestError("Manual transcript text contains no usable content.")

    segments: list[TranscriptSegmentContract] = []
    cursor = 0.0
    for seq, text in enumerate(raw_chunks, start=1):
        word_count = max(1, len(text.split()))
        duration = max(5.0, round(word_count / 2.5, 2))
        start_time = round(cursor, 3)
        end_time = round(cursor + duration, 3)
        segments.append(
            TranscriptSegmentContract(
                sequence_number=seq,
                start_time=start_time,
                end_time=end_time,
                text=text,
            )
        )
        cursor = end_time
    return segments


def _fmt_ts(seconds: float, *, sep: str) -> str:
    total_ms = max(0, round(seconds * 1000))
    ms = total_ms % 1000
    total_sec = total_ms // 1000
    sec = total_sec % 60
    total_min = total_sec // 60
    minute = total_min % 60
    hour = total_min // 60
    return f"{hour:02d}:{minute:02d}:{sec:02d}{sep}{ms:03d}"


def format_transcript_txt(segments: list[TranscriptSegmentContract], full_text: str) -> str:
    if segments:
        return "\n".join(f"[{_fmt_ts(s.start_time, sep='.')}] {s.text}" for s in segments)
    return full_text


def format_transcript_srt(segments: list[TranscriptSegmentContract]) -> str:
    blocks = []
    for seg in segments:
        blocks.append(
            f"{seg.sequence_number}\n"
            f"{_fmt_ts(seg.start_time, sep=',')} --> {_fmt_ts(seg.end_time, sep=',')}\n"
            f"{seg.text}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def format_transcript_vtt(segments: list[TranscriptSegmentContract]) -> str:
    blocks = ["WEBVTT"]
    for seg in segments:
        blocks.append(
            f"{_fmt_ts(seg.start_time, sep='.')} --> {_fmt_ts(seg.end_time, sep='.')}\n"
            f"{seg.text}"
        )
    return "\n\n".join(blocks) + "\n"
