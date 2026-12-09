"""Strict Pydantic v2 schemas for Lecture Understanding, Traceability, and Playlist Analysis."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

EvidenceOrigin = Literal[
    "transcript_supported",
    "ai_reconstructed",
    "supplementary_ai",
    "uncertain",
]

OutputLanguage = Literal["en", "hi", "hinglish"]
AnalysisDepth = Literal["concise", "standard", "deep"]


class SourceReference(BaseModel):
    """Links extracted educational knowledge directly to transcript segments and timestamps."""

    transcript_segment_ids: list[str] = Field(default_factory=list)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    source_text: str = Field(default="")

    @model_validator(mode="after")
    def _validate_range(self) -> "SourceReference":
        if self.end_time < self.start_time:
            raise ValueError("SourceReference end_time cannot precede start_time.")
        return self


class Topic(BaseModel):
    topic_id: str
    title: str
    description: str
    subtopics: list[str] = Field(default_factory=list)
    sequence_number: int = Field(..., ge=1)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    concept_ids: list[str] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class Concept(BaseModel):
    concept_id: str
    title: str
    definition: str = ""
    detailed_explanation: str
    importance: str = ""
    sequence_number: int = Field(..., ge=1)
    prerequisites: list[str] = Field(default_factory=list)
    related_concepts: list[str] = Field(default_factory=list)
    evidence_origin: EvidenceOrigin = "transcript_supported"
    source_references: list[SourceReference] = Field(default_factory=list)


class DefinitionItem(BaseModel):
    definition_id: str
    term: str
    definition: str
    context: str = ""
    sequence_number: int = Field(..., ge=1)
    evidence_origin: EvidenceOrigin = "transcript_supported"
    source_references: list[SourceReference] = Field(default_factory=list)


class Example(BaseModel):
    example_id: str
    title: str
    problem_statement: str
    solution_steps: list[str] = Field(default_factory=list)
    final_answer: str | None = None
    example_type: Literal[
        "worked_problem",
        "demonstration",
        "real_world",
        "code",
        "professor_example",
        "supplementary",
    ] = "professor_example"
    is_professor_provided: bool = True
    sequence_number: int = Field(..., ge=1)
    evidence_origin: EvidenceOrigin = "transcript_supported"
    source_references: list[SourceReference] = Field(default_factory=list)


class Equation(BaseModel):
    equation_id: str
    description: str
    latex_expression: str
    variables: dict[str, str] = Field(default_factory=dict)
    units: dict[str, str] = Field(default_factory=dict)
    derivation_steps: list[str] = Field(default_factory=list)
    numerical_substitutions: list[str] = Field(default_factory=list)
    final_result: str | None = None
    is_uncertain: bool = False
    uncertainty_note: str | None = None
    sequence_number: int = Field(..., ge=1)
    evidence_origin: EvidenceOrigin = "transcript_supported"
    source_references: list[SourceReference] = Field(default_factory=list)


class Comparison(BaseModel):
    comparison_id: str
    title: str
    compared_items: list[str] = Field(default_factory=list)
    criteria: list[dict[str, str]] = Field(default_factory=list)
    summary: str
    sequence_number: int = Field(..., ge=1)
    evidence_origin: EvidenceOrigin = "transcript_supported"
    source_references: list[SourceReference] = Field(default_factory=list)


class ImportantPoint(BaseModel):
    point_id: str
    category: Literal[
        "definition",
        "observation",
        "warning",
        "lecturer_emphasis",
        "conclusion",
    ]
    statement: str
    sequence_number: int = Field(..., ge=1)
    evidence_origin: EvidenceOrigin = "transcript_supported"
    source_references: list[SourceReference] = Field(default_factory=list)


class TeachingSequenceStep(BaseModel):
    step_number: int = Field(..., ge=1)
    stage_type: Literal[
        "introduction",
        "topic",
        "definition",
        "explanation",
        "example",
        "derivation",
        "comparison",
        "important_point",
        "conclusion",
    ]
    title: str
    summary: str
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    referenced_ids: list[str] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)


class QualityReport(BaseModel):
    transcript_coverage: float = Field(..., ge=0.0, le=1.0)
    covered_segment_count: int = Field(..., ge=0)
    total_segment_count: int = Field(..., ge=0)
    unsupported_claims: list[str] = Field(default_factory=list)
    missing_sections: list[str] = Field(default_factory=list)
    uncertain_extractions: list[str] = Field(default_factory=list)
    invalid_reference_count: int = Field(default=0, ge=0)
    schema_validation_status: Literal["valid", "valid_with_warnings", "invalid"] = "valid"


class LectureUnderstanding(BaseModel):
    """Complete structured educational output consumed by Phase 4."""

    lecture_id: str
    lecture_title: str
    detected_language: str
    output_language: str = "en"
    subject: str
    main_topic: str
    overview: str
    learning_objectives: list[str] = Field(default_factory=list)
    topic_sequence: list[Topic] = Field(default_factory=list)
    teaching_sequence: list[TeachingSequenceStep] = Field(default_factory=list)
    concepts: list[Concept] = Field(default_factory=list)
    definitions: list[DefinitionItem] = Field(default_factory=list)
    examples: list[Example] = Field(default_factory=list)
    equations: list[Equation] = Field(default_factory=list)
    comparisons: list[Comparison] = Field(default_factory=list)
    important_points: list[ImportantPoint] = Field(default_factory=list)
    conclusion: str = ""
    source_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    quality_report: QualityReport


# ---- Intermediate Multi-Pass LLM Extraction Schemas ----


class Pass1OverviewOutput(BaseModel):
    """Pass 1 output: broad subject, main topic, overview, and learning objectives."""

    subject: str
    main_topic: str
    overview: str
    learning_objectives: list[str] = Field(default_factory=list)
    conclusion: str = ""


class Pass2TopicBoundary(BaseModel):
    title: str
    description: str
    subtopics: list[str] = Field(default_factory=list)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    segment_ids: list[str] = Field(default_factory=list)


class Pass2TopicPlan(BaseModel):
    """Pass 2 output: ordered topic segmentation preserving lecture flow."""

    topics: list[Pass2TopicBoundary] = Field(default_factory=list)


class Pass3ChunkExtraction(BaseModel):
    """Pass 3 output for a single chunk: concepts, definitions, examples, equations, points."""

    concepts: list[Concept] = Field(default_factory=list)
    definitions: list[DefinitionItem] = Field(default_factory=list)
    examples: list[Example] = Field(default_factory=list)
    equations: list[Equation] = Field(default_factory=list)
    comparisons: list[Comparison] = Field(default_factory=list)
    important_points: list[ImportantPoint] = Field(default_factory=list)


# ---- Playlist-Level Understanding Schemas ----


class PlaylistLectureSummary(BaseModel):
    lecture_id: str
    lecture_title: str
    playlist_position: int
    main_topic: str
    topics: list[str] = Field(default_factory=list)
    concept_titles: list[str] = Field(default_factory=list)


class PlaylistTopicEntry(BaseModel):
    sequence_number: int = Field(..., ge=1)
    lecture_id: str
    lecture_title: str
    topic_title: str
    description: str
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)


class RepeatedConceptEntry(BaseModel):
    concept_title: str
    lecture_ids: list[str] = Field(default_factory=list)
    lecture_titles: list[str] = Field(default_factory=list)
    occurrence_count: int = Field(..., ge=2)


class CrossLectureRelationship(BaseModel):
    from_lecture_id: str
    from_lecture_title: str
    to_lecture_id: str
    to_lecture_title: str
    relationship_type: Literal["prerequisite", "builds_upon", "shared_concept"]
    shared_concepts: list[str] = Field(default_factory=list)
    evidence_note: str


class PlaylistUnderstanding(BaseModel):
    """Structured cross-lecture synthesis preserving original playlist ordering."""

    source_id: str
    playlist_title: str
    output_language: str = "en"
    subject_overview: str
    lecture_summaries: list[PlaylistLectureSummary] = Field(default_factory=list)
    combined_topic_sequence: list[PlaylistTopicEntry] = Field(default_factory=list)
    repeated_concepts: list[RepeatedConceptEntry] = Field(default_factory=list)
    cross_lecture_relationships: list[CrossLectureRelationship] = Field(default_factory=list)
    prerequisite_graph: list[dict[str, str]] = Field(default_factory=list)
