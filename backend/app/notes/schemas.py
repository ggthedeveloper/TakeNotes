"""Strict Pydantic v2 schemas for Phase 4 Structured Notes Documents."""

from typing import Literal

from pydantic import BaseModel, Field

from app.understanding.schemas import EvidenceOrigin, OutputLanguage, SourceReference

NotesGenerationMode = Literal[
    "professor",
    "detailed",
    "beginner",
    "exam",
    "revision",
    "custom",
]

ContentBlockType = Literal[
    "heading",
    "paragraph",
    "bullet_list",
    "numbered_list",
    "definition",
    "equation",
    "derivation",
    "example",
    "solved_problem",
    "comparison_table",
    "diagram_spec",
    "professor_observation",
    "callout",
    "summary_box",
    "revision_flashcard",
]

VerificationStatus = Literal["unverified", "verified", "incomplete", "conflict"]


class CustomGenerationOptions(BaseModel):
    """Fine-grained customization options for custom notes mode."""

    tone: Literal["academic", "conversational", "concise", "exam_focused"] = "academic"
    depth: Literal["brief", "standard", "comprehensive"] = "comprehensive"
    include_analogies: bool = False
    include_derivations: bool = True
    include_examples: bool = True
    include_solved_problems: bool = True
    include_diagrams: bool = True
    include_flashcards: bool = False
    focus_topics: list[str] = Field(default_factory=list)
    custom_instructions: str = ""


class DiagramSpec(BaseModel):
    """Grounded Mermaid diagram specification derived strictly from lecture knowledge."""

    diagram_id: str
    title: str
    diagram_type: Literal["flowchart", "sequence", "state", "mindmap", "concept_map"] = "flowchart"
    mermaid_code: str
    caption: str = ""
    concept_labels: list[str] = Field(default_factory=list)
    is_grounded: bool = True
    source_references: list[SourceReference] = Field(default_factory=list)


class SolvedProblemData(BaseModel):
    """Structured representation of a solved lecture problem or numerical example."""

    problem_statement: str
    given_data: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    final_answer: str | None = None
    is_professor_provided: bool = True
    verification_status: VerificationStatus = "unverified"
    verification_note: str | None = None


class ContentBlock(BaseModel):
    """Atomic structured educational block inside a notes subsection."""

    block_id: str
    block_type: ContentBlockType
    title: str | None = None
    text: str = ""
    items: list[str] = Field(default_factory=list)
    latex: str | None = None
    variables: dict[str, str] = Field(default_factory=dict)
    steps: list[str] = Field(default_factory=list)
    table_headers: list[str] = Field(default_factory=list)
    table_rows: list[list[str]] = Field(default_factory=list)
    diagram: DiagramSpec | None = None
    solved_problem: SolvedProblemData | None = None
    answer: str | None = None
    callout_kind: Literal["tip", "warning", "exam_tip", "misconception", "note"] | None = None
    evidence_origin: EvidenceOrigin = "transcript_supported"
    verification_status: VerificationStatus | None = None
    verification_note: str | None = None
    source_references: list[SourceReference] = Field(default_factory=list)


class NotesSubsection(BaseModel):
    """Focused subsection covering a subtopic, concept, or worked example."""

    subsection_id: str
    title: str
    sequence_number: int = Field(..., ge=1)
    start_time: float = Field(default=0.0, ge=0.0)
    end_time: float = Field(default=0.0, ge=0.0)
    blocks: list[ContentBlock] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class NotesSection(BaseModel):
    """Top-level topic section aligned with lecture or playlist teaching sequence."""

    section_id: str
    title: str
    sequence_number: int = Field(..., ge=1)
    lecture_id: str | None = None
    lecture_title: str | None = None
    topic_id: str | None = None
    summary: str = ""
    start_time: float = Field(default=0.0, ge=0.0)
    end_time: float = Field(default=0.0, ge=0.0)
    covered_concept_ids: list[str] = Field(default_factory=list)
    covered_definition_ids: list[str] = Field(default_factory=list)
    covered_example_ids: list[str] = Field(default_factory=list)
    covered_equation_ids: list[str] = Field(default_factory=list)
    blocks: list[ContentBlock] = Field(default_factory=list)
    subsections: list[NotesSubsection] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class TableOfContentsItem(BaseModel):
    """Navigational TOC entry linked to section and timestamp."""

    section_id: str
    title: str
    sequence_number: int = Field(..., ge=1)
    start_time: float = Field(default=0.0, ge=0.0)
    end_time: float = Field(default=0.0, ge=0.0)
    lecture_title: str | None = None


class FormulaSheetEntry(BaseModel):
    """Quick-reference formula extracted from lecture equations."""

    equation_id: str
    name: str
    latex: str
    variables: dict[str, str] = Field(default_factory=dict)
    conditions: str | None = None
    verification_status: VerificationStatus = "unverified"
    source_references: list[SourceReference] = Field(default_factory=list)


class GlossaryEntry(BaseModel):
    """Key term definition for exam and quick revision lookup."""

    definition_id: str
    term: str
    definition: str
    context: str = ""
    source_references: list[SourceReference] = Field(default_factory=list)


class NotesCoverageReport(BaseModel):
    """Audits Phase 3 concept/example/equation coverage and source grounding."""

    total_concepts: int = Field(default=0, ge=0)
    covered_concepts: int = Field(default=0, ge=0)
    total_definitions: int = Field(default=0, ge=0)
    covered_definitions: int = Field(default=0, ge=0)
    total_examples: int = Field(default=0, ge=0)
    covered_examples: int = Field(default=0, ge=0)
    total_equations: int = Field(default=0, ge=0)
    covered_equations: int = Field(default=0, ge=0)
    coverage_score: float = Field(default=1.0, ge=0.0, le=1.0)
    missing_concept_titles: list[str] = Field(default_factory=list)
    missing_definition_terms: list[str] = Field(default_factory=list)
    missing_example_titles: list[str] = Field(default_factory=list)
    missing_equation_descriptions: list[str] = Field(default_factory=list)
    invalid_reference_count: int = Field(default=0, ge=0)
    duplicate_block_count: int = Field(default=0, ge=0)
    unverified_math_count: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)


class TopicSectionDraft(BaseModel):
    """LLM structured output for generating one topic section at a time."""

    title: str
    summary: str = ""
    blocks: list[ContentBlock] = Field(default_factory=list)
    subsections: list[NotesSubsection] = Field(default_factory=list)


class LectureNotesDocument(BaseModel):
    """Complete structured, versionable educational notes document (Phase 4 root output)."""

    document_id: str | None = None
    title: str
    subtitle: str = ""
    generation_mode: NotesGenerationMode = "detailed"
    language: OutputLanguage = "en"
    scope: Literal["lecture", "playlist"] = "lecture"
    lecture_id: str | None = None
    source_id: str | None = None
    analysis_id: str | None = None
    overview: str = ""
    learning_objectives: list[str] = Field(default_factory=list)
    table_of_contents: list[TableOfContentsItem] = Field(default_factory=list)
    sections: list[NotesSection] = Field(default_factory=list)
    formula_sheet: list[FormulaSheetEntry] = Field(default_factory=list)
    glossary: list[GlossaryEntry] = Field(default_factory=list)
    exam_checklist: list[str] = Field(default_factory=list)
    quick_revision_summary: list[str] = Field(default_factory=list)
    provider: str = "mock"
    model: str = "mock-lecture-understanding-v1"
    custom_options: CustomGenerationOptions | None = None
    coverage_report: NotesCoverageReport = Field(default_factory=NotesCoverageReport)
