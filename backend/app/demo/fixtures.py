# ruff: noqa: E501
"""Deterministic offline demo course fixtures: Linear Algebra — Complete Lecture Series."""

from __future__ import annotations

from typing import Any

from app.notes.schemas import LectureNotesDocument
from app.understanding.schemas import LectureUnderstanding, PlaylistUnderstanding

DEMO_PROJECT_KEY = "linear_algebra_complete_series"
DEMO_PROJECT_TITLE = "Linear Algebra — Complete Lecture Series"
DEMO_PROJECT_DESCRIPTION = (
    "DEMO • Deterministic offline course showcasing timestamped transcripts, structured "
    "concept analysis, topic-wise notes, LaTeX equations, worked examples, Mermaid diagrams, "
    "and multi-format exports (PDF, Handwritten PDF, HTML, Markdown, TXT, PNG, SVG)."
)
DEMO_SOURCE_URL = "https://www.youtube.com/playlist?list=PLDemoLinearAlgebraSeries"
DEMO_PROVIDER_ID = "demo_fixture"
DEMO_MODEL_ID = "deterministic-offline-v1"

LECTURE_1_SEGMENTS: list[tuple[float, float, str]] = [
    (
        0.0,
        45.0,
        "Welcome to Linear Algebra Lecture 1. Today we build from the ground up: vector spaces, "
        "subspaces, linear independence, and basis and dimension.",
    ),
    (
        45.0,
        105.0,
        "Definition: A vector space V over the real numbers R is a nonempty set equipped with vector "
        "addition u + v and scalar multiplication c u satisfying ten axioms including closure, "
        "associativity, additive identity 0, and additive inverses.",
    ),
    (
        105.0,
        165.0,
        "A subset W of V is a subspace of V if and only if three conditions hold: first, the zero "
        "vector 0 is in W; second, W is closed under addition; third, W is closed under scalar multiplication.",
    ),
    (
        165.0,
        225.0,
        "Worked Example 1: Consider W = {(x, y, z) in R^3 : x - 2y + z = 0}. Notice (0, 0, 0) satisfies "
        "0 - 0 + 0 = 0, and sums or scalar multiples of solutions still satisfy the homogeneous equation, "
        "so W is a valid plane subspace through the origin.",
    ),
    (
        225.0,
        290.0,
        "Vectors v1, v2, ..., vk are linearly independent when the equation c1 v1 + c2 v2 + ... + ck vk = 0 "
        "has only the trivial solution c1 = c2 = ... = ck = 0.",
    ),
    (
        290.0,
        355.0,
        "Worked Example 2: Test v1 = (1, 2, 0), v2 = (0, 1, 3), and v3 = (1, 3, 3). Notice v1 + v2 = v3, "
        "so 1*v1 + 1*v2 - 1*v3 = 0 gives a non-trivial combination; therefore the set is linearly dependent.",
    ),
    (
        355.0,
        420.0,
        "A basis B of vector space V is a linearly independent set that spans V. Every basis of V has "
        "the exact same number of vectors, called the dimension dim(V). For R^n, dim(R^n) = n.",
    ),
]

LECTURE_2_SEGMENTS: list[tuple[float, float, str]] = [
    (
        0.0,
        48.0,
        "In Lecture 2 we move from vector spaces to linear transformations represented by matrices, "
        "and uncover their geometric invariant directions through eigenvalues and eigenvectors.",
    ),
    (
        48.0,
        110.0,
        "A matrix transformation T(x) = A x maps vectors in R^n to R^n while preserving vector addition "
        "and scalar multiplication: T(u + v) = T(u) + T(v) and T(c u) = c T(u).",
    ),
    (
        110.0,
        175.0,
        "Definition: A non-zero vector v is an eigenvector of an n-by-n matrix A with scalar eigenvalue "
        "lambda if A v = lambda v. Geometrically, A only scales v along its own line without rotating it.",
    ),
    (
        175.0,
        245.0,
        "Rewriting A v = lambda I v gives the homogeneous system (A - lambda I) v = 0. For a non-zero "
        "eigenvector v to exist, A - lambda I must be singular, giving the characteristic equation "
        "det(A - lambda I) = 0.",
    ),
    (
        245.0,
        320.0,
        "Worked Example 1: Find the eigenvalues of A = [[4, 1], [2, 3]]. We compute det([[4 - lambda, 1], "
        "[2, 3 - lambda]]) = (4 - lambda)(3 - lambda) - 2 = lambda^2 - 7*lambda + 10 = (lambda - 5)(lambda - 2) = 0, "
        "yielding eigenvalues lambda1 = 5 and lambda2 = 2.",
    ),
    (
        320.0,
        390.0,
        "Worked Example 2: For lambda1 = 5, solve (A - 5I)v = [[-1, 1], [2, -2]] v = 0 to find eigenvector "
        "v1 = (1, 1). For lambda2 = 2, (A - 2I)v = [[2, 1], [2, 1]] v = 0 gives v2 = (1, -2).",
    ),
    (
        390.0,
        450.0,
        "Notice how Lecture 1 connects directly here: each eigenspace E_lambda = Null(A - lambda I) is a "
        "subspace of R^n, and when A has n linearly independent eigenvectors it diagonalizes as A = P D P^{-1}.",
    ),
]


def _seg_ref(
    seg_ids: list[str], segments: list[tuple[float, float, str]], idx: int
) -> dict[str, Any]:
    start, end, text = segments[idx]
    return {
        "transcript_segment_ids": [seg_ids[idx]],
        "start_time": start,
        "end_time": end,
        "source_text": text,
    }


def build_lecture_1_analysis(
    lecture_id: str, seg_ids: list[str], output_language: str
) -> dict[str, Any]:
    segs = LECTURE_1_SEGMENTS
    data = {
        "lecture_id": lecture_id,
        "lecture_title": "Lecture 1: Vector Spaces, Subspaces, Linear Independence & Basis",
        "detected_language": "en",
        "output_language": output_language,
        "subject": "Linear Algebra",
        "main_topic": "Vector Spaces, Subspaces, Linear Independence, Basis & Dimension",
        "overview": (
            "[Offline Demo Fixture] Builds the algebraic structure of vector spaces over R, proves "
            "the 3-part subspace test, distinguishes linear independence from dependence, and defines "
            "basis and dimension with step-by-step worked examples."
        ),
        "learning_objectives": [
            "Verify vector space axioms for sets with vector addition and scalar multiplication.",
            "Apply the 3-condition subspace test (zero vector, additive closure, scalar closure).",
            "Test sets of vectors for linear independence by solving c1*v1 + ... + ck*vk = 0.",
            "Determine a basis and compute dimension dim(V) for subspaces of R^n.",
        ],
        "topic_sequence": [
            {
                "topic_id": "la1_t1",
                "title": "Vector Spaces & Axioms",
                "description": "Formal definition of vector space V over R under addition and scaling.",
                "subtopics": ["Vector addition", "Scalar multiplication", "Zero vector"],
                "sequence_number": 1,
                "start_time": 0.0,
                "end_time": 105.0,
                "concept_ids": ["la1_c1"],
                "source_references": [_seg_ref(seg_ids, segs, 1)],
            },
            {
                "topic_id": "la1_t2",
                "title": "Subspaces & Closure Conditions",
                "description": "Three minimal conditions verifying when subset W <= V is a subspace.",
                "subtopics": [
                    "Zero vector membership",
                    "Closure under addition",
                    "Closure under scaling",
                ],
                "sequence_number": 2,
                "start_time": 105.0,
                "end_time": 225.0,
                "concept_ids": ["la1_c2"],
                "source_references": [_seg_ref(seg_ids, segs, 2), _seg_ref(seg_ids, segs, 3)],
            },
            {
                "topic_id": "la1_t3",
                "title": "Linear Independence vs. Dependence",
                "description": "Homogeneous linear combination test c1*v1 + ... + ck*vk = 0.",
                "subtopics": ["Trivial solution", "Non-trivial combination", "Redundant vectors"],
                "sequence_number": 3,
                "start_time": 225.0,
                "end_time": 355.0,
                "concept_ids": ["la1_c3"],
                "source_references": [_seg_ref(seg_ids, segs, 4), _seg_ref(seg_ids, segs, 5)],
            },
            {
                "topic_id": "la1_t4",
                "title": "Basis & Dimension",
                "description": "Minimal spanning sets and invariant coordinate count dim(V).",
                "subtopics": ["Spanning set", "Basis uniqueness of size", "Standard basis of R^n"],
                "sequence_number": 4,
                "start_time": 355.0,
                "end_time": 420.0,
                "concept_ids": ["la1_c4"],
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "teaching_sequence": [
            {
                "step_number": 1,
                "stage_type": "definition",
                "title": "Vector Space Definition",
                "summary": "Introduce V over R with addition and scalar multiplication.",
                "start_time": 45.0,
                "end_time": 105.0,
                "referenced_ids": ["la1_c1", "la1_d1"],
                "source_references": [_seg_ref(seg_ids, segs, 1)],
            },
            {
                "step_number": 2,
                "stage_type": "example",
                "title": "Homogeneous Plane Subspace Check",
                "summary": "Verify W = {(x,y,z) : x - 2y + z = 0} satisfies all three subspace conditions.",
                "start_time": 105.0,
                "end_time": 225.0,
                "referenced_ids": ["la1_c2", "la1_ex1"],
                "source_references": [_seg_ref(seg_ids, segs, 2), _seg_ref(seg_ids, segs, 3)],
            },
            {
                "step_number": 3,
                "stage_type": "example",
                "title": "Linear Dependence Detection",
                "summary": "Observe v1 + v2 - v3 = 0 for {(1,2,0), (0,1,3), (1,3,3)}.",
                "start_time": 225.0,
                "end_time": 355.0,
                "referenced_ids": ["la1_c3", "la1_ex2"],
                "source_references": [_seg_ref(seg_ids, segs, 4), _seg_ref(seg_ids, segs, 5)],
            },
            {
                "step_number": 4,
                "stage_type": "conclusion",
                "title": "Basis and Dimension Theorem",
                "summary": "Combine span and linear independence to define basis and dim(R^n) = n.",
                "start_time": 355.0,
                "end_time": 420.0,
                "referenced_ids": ["la1_c4"],
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "concepts": [
            {
                "concept_id": "la1_c1",
                "title": "Vector Space",
                "definition": "A nonempty set V closed under vector addition and scalar multiplication satisfying 10 axioms.",
                "detailed_explanation": "Vector spaces unify geometric arrows in R^n, polynomials, and function spaces under shared linear operations.",
                "importance": "Provides the foundational setting for all linear operators and decompositions.",
                "sequence_number": 1,
                "prerequisites": [],
                "related_concepts": ["Subspace"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 1)],
            },
            {
                "concept_id": "la1_c2",
                "title": "Subspace",
                "definition": "A subset W of V containing 0 and closed under addition and scalar multiplication.",
                "detailed_explanation": "Rather than re-checking all 10 axioms, closure plus 0 in W suffices because inherited axioms already hold inside V.",
                "importance": "Column spaces, null spaces, and eigenspaces are all subspaces.",
                "sequence_number": 2,
                "prerequisites": ["Vector Space"],
                "related_concepts": ["Basis"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            },
            {
                "concept_id": "la1_c3",
                "title": "Linear Independence",
                "definition": "c1*v1 + ... + ck*vk = 0 implies c1 = ... = ck = 0.",
                "detailed_explanation": "No vector in a linearly independent set can be written as a linear combination of the others.",
                "importance": "Eliminates redundant coordinates when forming a minimal basis.",
                "sequence_number": 3,
                "prerequisites": ["Vector Space"],
                "related_concepts": ["Basis"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 4)],
            },
            {
                "concept_id": "la1_c4",
                "title": "Basis & Dimension",
                "definition": "A linearly independent spanning set B of V; dim(V) = |B|.",
                "detailed_explanation": "Every vector in V has unique coordinates relative to a chosen basis B.",
                "importance": "Fixes the degrees of freedom of a vector space cleanly.",
                "sequence_number": 4,
                "prerequisites": ["Subspace", "Linear Independence"],
                "related_concepts": ["Eigenspace"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "definitions": [
            {
                "definition_id": "la1_d1",
                "term": "Subspace Test",
                "definition": "W <= V iff (1) 0 in W, (2) u+v in W for all u,v in W, and (3) c*u in W for all scalars c.",
                "context": "Used to verify planes/lines through the origin.",
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            },
            {
                "definition_id": "la1_d2",
                "term": "Basis",
                "definition": "A minimal spanning set that is both linearly independent and spans V.",
                "context": "Standard basis of R^3 has dimension 3.",
                "sequence_number": 2,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "examples": [
            {
                "example_id": "la1_ex1",
                "title": "Verify Plane Through Origin Is a Subspace",
                "problem_statement": "Show W = {(x, y, z) in R^3 : x - 2y + z = 0} is a subspace of R^3.",
                "solution_steps": [
                    "Check zero vector: (0) - 2(0) + (0) = 0, so (0, 0, 0) is in W.",
                    "Closure under addition: If x1 - 2y1 + z1 = 0 and x2 - 2y2 + z2 = 0, adding gives (x1+x2) - 2(y1+y2) + (z1+z2) = 0.",
                    "Closure under scaling: c*(x - 2y + z) = (cx) - 2(cy) + (cz) = 0 for all real scalars c.",
                ],
                "final_answer": "W is a subspace of R^3.",
                "example_type": "worked_problem",
                "is_professor_provided": True,
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 3)],
            },
            {
                "example_id": "la1_ex2",
                "title": "Linear Dependence Test in R^3",
                "problem_statement": "Determine whether {(1, 2, 0), (0, 1, 3), (1, 3, 3)} is linearly independent.",
                "solution_steps": [
                    "Set up c1*(1,2,0) + c2*(0,1,3) + c3*(1,3,3) = (0,0,0).",
                    "Observe v1 + v2 = (1+0, 2+1, 0+3) = (1, 3, 3) = v3.",
                    "Choose c1 = 1, c2 = 1, c3 = -1 (non-trivial coefficients summing to 0).",
                ],
                "final_answer": "Linearly dependent (v3 = v1 + v2).",
                "example_type": "worked_problem",
                "is_professor_provided": True,
                "sequence_number": 2,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 5)],
            },
        ],
        "equations": [
            {
                "equation_id": "la1_eq1",
                "description": "Linear Independence Condition",
                "latex_expression": "c_1 \\mathbf{v}_1 + c_2 \\mathbf{v}_2 + \\dots + c_k \\mathbf{v}_k = \\mathbf{0}",
                "variables": {"c_i": "Scalar coefficients", "v_i": "Vectors in V"},
                "units": {},
                "derivation_steps": ["Solve homogeneous linear system [v1 ... vk] c = 0."],
                "numerical_substitutions": [],
                "final_result": "Independent iff c_1 = ... = c_k = 0 only",
                "is_uncertain": False,
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 4)],
            }
        ],
        "comparisons": [
            {
                "comparison_id": "la1_cmp1",
                "title": "Spanning Set vs. Basis",
                "compared_items": ["Spanning Set", "Basis"],
                "criteria": [
                    {"criterion": "Covers all of V", "Spanning Set": "Yes", "Basis": "Yes"},
                    {
                        "criterion": "Linearly independent",
                        "Spanning Set": "Optional",
                        "Basis": "Required",
                    },
                    {
                        "criterion": "Unique coordinates",
                        "Spanning Set": "Not guaranteed",
                        "Basis": "Always unique",
                    },
                ],
                "summary": "A basis removes all redundant vectors from a spanning set while keeping full coverage.",
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            }
        ],
        "important_points": [
            {
                "point_id": "la1_pt1",
                "category": "warning",
                "statement": "Any subset missing the zero vector (such as a shifted plane x - 2y + z = 5) is never a subspace.",
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            }
        ],
        "conclusion": "Bases give every finite-dimensional vector space a well-defined dimension dim(V).",
        "source_coverage": 1.0,
        "quality_report": {
            "transcript_coverage": 1.0,
            "covered_segment_count": len(segs),
            "total_segment_count": len(segs),
            "unsupported_claims": [],
            "missing_sections": [],
            "uncertain_extractions": [],
            "invalid_reference_count": 0,
            "schema_validation_status": "valid",
        },
    }
    return LectureUnderstanding.model_validate(data).model_dump(mode="json")


def build_lecture_2_analysis(
    lecture_id: str, seg_ids: list[str], output_language: str
) -> dict[str, Any]:
    segs = LECTURE_2_SEGMENTS
    data = {
        "lecture_id": lecture_id,
        "lecture_title": "Lecture 2: Eigenvalues, Eigenvectors, Characteristic Equation & Matrix Transformations",
        "detected_language": "en",
        "output_language": output_language,
        "subject": "Linear Algebra",
        "main_topic": "Matrix Transformations, Eigenvalues, Eigenvectors & Characteristic Equation",
        "overview": (
            "[Offline Demo Fixture] Connects matrix transformations T(x) = Ax to spectral geometry: "
            "deriving det(A - lambda I) = 0, computing eigenvalues and eigenspaces Null(A - lambda I), "
            "and interpreting diagonalization A = P D P^{-1}."
        ),
        "learning_objectives": [
            "Model linear maps as matrix transformations T(x) = Ax.",
            "Formulate and solve the characteristic equation det(A - lambda I) = 0.",
            "Compute non-zero eigenvectors by solving (A - lambda I)v = 0.",
            "Connect eigenspaces back to subspaces and diagonalization A = P D P^{-1}.",
        ],
        "topic_sequence": [
            {
                "topic_id": "la2_t1",
                "title": "Matrix Transformations",
                "description": "Linear maps T(x) = Ax preserving addition and scaling.",
                "subtopics": ["Linearity axioms", "Geometric stretching & rotation"],
                "sequence_number": 1,
                "start_time": 0.0,
                "end_time": 110.0,
                "concept_ids": ["la2_c1"],
                "source_references": [_seg_ref(seg_ids, segs, 1)],
            },
            {
                "topic_id": "la2_t2",
                "title": "Eigenvalues & Eigenvectors",
                "description": "Invariant directions satisfying Av = lambda v with v != 0.",
                "subtopics": ["Scaling factor lambda", "Non-zero eigenvector requirement"],
                "sequence_number": 2,
                "start_time": 110.0,
                "end_time": 175.0,
                "concept_ids": ["la2_c2"],
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            },
            {
                "topic_id": "la2_t3",
                "title": "Characteristic Equation & Computation",
                "description": "Singularity condition det(A - lambda I) = 0 and null-space solving.",
                "subtopics": ["Characteristic polynomial", "Solving (A - lambda I)v = 0"],
                "sequence_number": 3,
                "start_time": 175.0,
                "end_time": 390.0,
                "concept_ids": ["la2_c3"],
                "source_references": [
                    _seg_ref(seg_ids, segs, 3),
                    _seg_ref(seg_ids, segs, 4),
                    _seg_ref(seg_ids, segs, 5),
                ],
            },
            {
                "topic_id": "la2_t4",
                "title": "Eigenspaces & Diagonalization",
                "description": "E_lambda as a subspace and A = P D P^{-1} using independent eigenvectors.",
                "subtopics": ["Null space subspace", "Eigenbasis diagonalization"],
                "sequence_number": 4,
                "start_time": 390.0,
                "end_time": 450.0,
                "concept_ids": ["la2_c4"],
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "teaching_sequence": [
            {
                "step_number": 1,
                "stage_type": "definition",
                "title": "Matrix Transformation T(x) = Ax",
                "summary": "Review additivity and homogeneity of matrix maps.",
                "start_time": 48.0,
                "end_time": 110.0,
                "referenced_ids": ["la2_c1"],
                "source_references": [_seg_ref(seg_ids, segs, 1)],
            },
            {
                "step_number": 2,
                "stage_type": "derivation",
                "title": "Characteristic Equation Derivation",
                "summary": "Move from Av = lambda v to (A - lambda I)v = 0 and det(A - lambda I) = 0.",
                "start_time": 110.0,
                "end_time": 245.0,
                "referenced_ids": ["la2_c2", "la2_eq1"],
                "source_references": [_seg_ref(seg_ids, segs, 2), _seg_ref(seg_ids, segs, 3)],
            },
            {
                "step_number": 3,
                "stage_type": "example",
                "title": "2x2 Eigenvalue & Eigenvector Walkthrough",
                "summary": "Solve A = [[4,1],[2,3]] to obtain lambda1 = 5, v1 = (1,1) and lambda2 = 2, v2 = (1,-2).",
                "start_time": 245.0,
                "end_time": 390.0,
                "referenced_ids": ["la2_c3", "la2_ex1", "la2_ex2"],
                "source_references": [_seg_ref(seg_ids, segs, 4), _seg_ref(seg_ids, segs, 5)],
            },
            {
                "step_number": 4,
                "stage_type": "conclusion",
                "title": "Subspace Link & Diagonalization",
                "summary": "Eigenspaces form subspaces; n independent eigenvectors give A = P D P^{-1}.",
                "start_time": 390.0,
                "end_time": 450.0,
                "referenced_ids": ["la2_c4"],
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "concepts": [
            {
                "concept_id": "la2_c1",
                "title": "Matrix Transformation",
                "definition": "Map T(x) = A x satisfying T(u+v)=T(u)+T(v) and T(cu)=cT(u).",
                "detailed_explanation": "Every linear transformation between finite-dimensional spaces has a matrix representation once bases are fixed.",
                "importance": "Translates geometry into matrix algebra.",
                "sequence_number": 1,
                "prerequisites": ["Vector Space"],
                "related_concepts": ["Eigenvalue"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 1)],
            },
            {
                "concept_id": "la2_c2",
                "title": "Eigenvalues & Eigenvectors",
                "definition": "A v = lambda v for non-zero vector v.",
                "detailed_explanation": "Eigenvectors keep their direction under transformation A, changing length by factor lambda.",
                "importance": "Core to PCA, differential equations, and stability analysis.",
                "sequence_number": 2,
                "prerequisites": ["Matrix Transformation"],
                "related_concepts": ["Characteristic Equation"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            },
            {
                "concept_id": "la2_c3",
                "title": "Characteristic Equation",
                "definition": "det(A - lambda I) = 0 determines eigenvalues lambda.",
                "detailed_explanation": "Singularity of A - lambda I guarantees a non-trivial null space of eigenvectors.",
                "importance": "Primary algebraic method for computing eigenvalues.",
                "sequence_number": 3,
                "prerequisites": ["Eigenvalues & Eigenvectors"],
                "related_concepts": ["Eigenspace"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 3)],
            },
            {
                "concept_id": "la2_c4",
                "title": "Eigenspace & Diagonalization",
                "definition": "E_lambda = Null(A - lambda I); A = P D P^{-1} when eigenvectors form a basis.",
                "detailed_explanation": "Each eigenspace is a valid subspace; independent eigenvectors simplify matrix powers to D^k.",
                "importance": "Bridges Lecture 1 subspaces with Lecture 2 spectral theory.",
                "sequence_number": 4,
                "prerequisites": ["Subspace", "Basis & Dimension"],
                "related_concepts": ["Eigenvalues & Eigenvectors"],
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "definitions": [
            {
                "definition_id": "la2_d1",
                "term": "Eigenpair (lambda, v)",
                "definition": "Scalar lambda and non-zero vector v satisfying A v = lambda v.",
                "context": "Notice v != 0 by definition, whereas lambda = 0 is allowed.",
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            },
            {
                "definition_id": "la2_d2",
                "term": "Characteristic Polynomial",
                "definition": "p(lambda) = det(A - lambda I), whose roots are the eigenvalues of A.",
                "context": "Degree n polynomial for an n-by-n matrix.",
                "sequence_number": 2,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 3)],
            },
        ],
        "examples": [
            {
                "example_id": "la2_ex1",
                "title": "Find Eigenvalues of A = [[4, 1], [2, 3]]",
                "problem_statement": "Compute the characteristic equation and eigenvalues of A = [[4, 1], [2, 3]].",
                "solution_steps": [
                    "Form A - lambda I = [[4 - lambda, 1], [2, 3 - lambda]].",
                    "Compute determinant: (4 - lambda)(3 - lambda) - (1)(2) = lambda^2 - 7*lambda + 10.",
                    "Factor: (lambda - 5)(lambda - 2) = 0.",
                ],
                "final_answer": "lambda1 = 5, lambda2 = 2",
                "example_type": "worked_problem",
                "is_professor_provided": True,
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 4)],
            },
            {
                "example_id": "la2_ex2",
                "title": "Find Eigenvectors for lambda1 = 5 and lambda2 = 2",
                "problem_statement": "Solve (A - lambda I)v = 0 for both eigenvalues.",
                "solution_steps": [
                    "For lambda1 = 5: (A - 5I)v = [[-1, 1], [2, -2]] v = 0 -> -x + y = 0 -> v1 = (1, 1).",
                    "For lambda2 = 2: (A - 2I)v = [[2, 1], [2, 1]] v = 0 -> 2x + y = 0 -> v2 = (1, -2).",
                    "Check A v1 = (5, 5) = 5 v1 and A v2 = (2, -4) = 2 v2.",
                ],
                "final_answer": "v1 = span{(1, 1)}, v2 = span{(1, -2)}",
                "example_type": "worked_problem",
                "is_professor_provided": True,
                "sequence_number": 2,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 5)],
            },
        ],
        "equations": [
            {
                "equation_id": "la2_eq1",
                "description": "Characteristic Equation",
                "latex_expression": "\\det(A - \\lambda I) = 0",
                "variables": {
                    "A": "n x n matrix",
                    "lambda": "Eigenvalue",
                    "I": "n x n identity matrix",
                },
                "units": {},
                "derivation_steps": [
                    "Start from A v = lambda v with v != 0.",
                    "Rewrite as (A - lambda I) v = 0.",
                    "Non-trivial solution requires det(A - lambda I) = 0.",
                ],
                "numerical_substitutions": ["For [[4,1],[2,3]]: (lambda - 5)(lambda - 2) = 0"],
                "final_result": "Roots lambda give the spectrum of A",
                "is_uncertain": False,
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 3)],
            }
        ],
        "comparisons": [
            {
                "comparison_id": "la2_cmp1",
                "title": "Standard Matrix Action vs. Eigenvector Action",
                "compared_items": ["General Vector x", "Eigenvector v"],
                "criteria": [
                    {
                        "criterion": "Direction after T(u)=Au",
                        "General Vector x": "Usually rotates & scales",
                        "Eigenvector v": "Invariant line (parallel)",
                    },
                    {
                        "criterion": "Formula",
                        "General Vector x": "y = A x",
                        "Eigenvector v": "A v = lambda v",
                    },
                ],
                "summary": "Eigenvectors simplify matrix multiplication to pure scalar multiplication.",
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            }
        ],
        "important_points": [
            {
                "point_id": "la2_pt1",
                "category": "observation",
                "statement": "Quick check on any 2x2 matrix: sum of eigenvalues equals trace(A) (4+3=7=5+2) and product equals det(A) (12-2=10=5*2).",
                "sequence_number": 1,
                "evidence_origin": "transcript_supported",
                "source_references": [_seg_ref(seg_ids, segs, 4)],
            }
        ],
        "conclusion": "Eigenspaces are subspaces whose independent basis vectors enable diagonalization A = P D P^{-1}.",
        "source_coverage": 1.0,
        "quality_report": {
            "transcript_coverage": 1.0,
            "covered_segment_count": len(segs),
            "total_segment_count": len(segs),
            "unsupported_claims": [],
            "missing_sections": [],
            "uncertain_extractions": [],
            "invalid_reference_count": 0,
            "schema_validation_status": "valid",
        },
    }
    return LectureUnderstanding.model_validate(data).model_dump(mode="json")


def build_playlist_analysis(
    *,
    source_id: str,
    lecture1_id: str,
    lecture2_id: str,
    output_language: str,
) -> dict[str, Any]:
    data = {
        "source_id": source_id,
        "playlist_title": DEMO_PROJECT_TITLE,
        "output_language": output_language,
        "subject_overview": (
            "[Offline Demo Fixture] Two-part progression from Vector Spaces, Subspaces, and Basis "
            "into Linear Matrix Transformations, Eigenvalues, Eigenvectors, and Diagonalization."
        ),
        "lecture_summaries": [
            {
                "lecture_id": lecture1_id,
                "lecture_title": "Lecture 1: Vector Spaces, Subspaces, Linear Independence & Basis",
                "playlist_position": 1,
                "main_topic": "Vector Spaces, Subspaces, Basis & Dimension",
                "topics": [
                    "Vector Spaces & Axioms",
                    "Subspaces",
                    "Linear Independence",
                    "Basis & Dimension",
                ],
                "concept_titles": [
                    "Vector Space",
                    "Subspace",
                    "Linear Independence",
                    "Basis & Dimension",
                ],
            },
            {
                "lecture_id": lecture2_id,
                "lecture_title": "Lecture 2: Eigenvalues, Eigenvectors, Characteristic Equation & Matrix Transformations",
                "playlist_position": 2,
                "main_topic": "Eigenvalues, Eigenvectors & Matrix Transformations",
                "topics": [
                    "Matrix Transformations",
                    "Eigenvalues & Eigenvectors",
                    "Characteristic Equation",
                    "Diagonalization",
                ],
                "concept_titles": [
                    "Matrix Transformation",
                    "Eigenvalues & Eigenvectors",
                    "Characteristic Equation",
                    "Eigenspace & Diagonalization",
                ],
            },
        ],
        "combined_topic_sequence": [
            {
                "sequence_number": 1,
                "lecture_id": lecture1_id,
                "lecture_title": "Lecture 1: Vector Spaces & Basis",
                "topic_title": "Vector Spaces & Subspace Test",
                "description": "10 axioms and 3-condition subspace test.",
                "start_time": 0.0,
                "end_time": 225.0,
            },
            {
                "sequence_number": 2,
                "lecture_id": lecture1_id,
                "lecture_title": "Lecture 1: Vector Spaces & Basis",
                "topic_title": "Linear Independence, Basis & Dimension",
                "description": "Coordinate bases and dim(R^n) = n.",
                "start_time": 225.0,
                "end_time": 420.0,
            },
            {
                "sequence_number": 3,
                "lecture_id": lecture2_id,
                "lecture_title": "Lecture 2: Eigenvalues & Eigenvectors",
                "topic_title": "Matrix Transformations & Characteristic Equation",
                "description": "From Av = lambda v to det(A - lambda I) = 0.",
                "start_time": 0.0,
                "end_time": 320.0,
            },
            {
                "sequence_number": 4,
                "lecture_id": lecture2_id,
                "lecture_title": "Lecture 2: Eigenvalues & Eigenvectors",
                "topic_title": "Eigenspaces & Diagonalization",
                "description": "Eigenbases connecting subspaces back to P D P^{-1}.",
                "start_time": 320.0,
                "end_time": 450.0,
            },
        ],
        "repeated_concepts": [
            {
                "concept_title": "Subspace",
                "lecture_ids": [lecture1_id, lecture2_id],
                "lecture_titles": ["Lecture 1", "Lecture 2"],
                "occurrence_count": 2,
            },
            {
                "concept_title": "Linear Independence & Basis",
                "lecture_ids": [lecture1_id, lecture2_id],
                "lecture_titles": ["Lecture 1", "Lecture 2"],
                "occurrence_count": 2,
            },
        ],
        "cross_lecture_relationships": [
            {
                "from_lecture_id": lecture1_id,
                "from_lecture_title": "Lecture 1: Vector Spaces & Basis",
                "to_lecture_id": lecture2_id,
                "to_lecture_title": "Lecture 2: Eigenvalues & Eigenvectors",
                "relationship_type": "prerequisite",
                "shared_concepts": ["Subspace", "Linear Independence", "Basis"],
                "evidence_note": "Eigenspaces Null(A - lambda I) are subspaces, and diagonalization A = P D P^{-1} requires a basis of linearly independent eigenvectors.",
            }
        ],
        "prerequisite_graph": [
            {"from": "Vector Spaces & Subspaces", "to": "Basis & Dimension"},
            {"from": "Basis & Dimension", "to": "Eigenbases & Diagonalization"},
        ],
    }
    return PlaylistUnderstanding.model_validate(data).model_dump(mode="json")


def build_lecture_1_notes(
    *,
    lecture_id: str,
    source_id: str,
    analysis_id: str,
    seg_ids: list[str],
    language: str,
) -> dict[str, Any]:
    segs = LECTURE_1_SEGMENTS
    lang_note = (
        "हिंदी नोट (Offline Demo): यह डेमो सामग्री स्थानीय फ़िक्स्चर पर आधारित है।"
        if language == "hi"
        else (
            "Hinglish Demo Note: Yeh study notes deterministic offline demo fixtures par based hain."
            if language == "hinglish"
            else "Offline Demo Notice: Prepared from deterministic local course fixtures (not generated by a live external AI provider)."
        )
    )
    doc = {
        "title": "Lecture 1: Vector Spaces, Subspaces, Linear Independence & Basis",
        "subtitle": "DEMO • Linear Algebra Foundations (Deterministic Offline Notes)",
        "generation_mode": "detailed",
        "language": language,
        "scope": "lecture",
        "lecture_id": lecture_id,
        "source_id": source_id,
        "analysis_id": analysis_id,
        "overview": (
            f"{lang_note} Covers vector space axioms, the 3-condition subspace test, linear "
            "independence, spanning sets, basis, and dimension dim(V) with solved examples."
        ),
        "learning_objectives": [
            "Define a vector space V over R and check closure axioms.",
            "Prove whether a subset W <= V is a subspace using the 3-part subspace test.",
            "Distinguish linearly independent sets from dependent sets using homogeneous equations.",
            "Construct a basis and compute dimension dim(V).",
        ],
        "table_of_contents": [
            {
                "section_id": "sec1_vec_spaces",
                "title": "Vector Spaces & The Subspace Test",
                "sequence_number": 1,
                "start_time": 0.0,
                "end_time": 225.0,
                "lecture_title": "Lecture 1",
            },
            {
                "section_id": "sec2_indep_basis",
                "title": "Linear Independence, Basis & Dimension",
                "sequence_number": 2,
                "start_time": 225.0,
                "end_time": 420.0,
                "lecture_title": "Lecture 1",
            },
        ],
        "sections": [
            {
                "section_id": "sec1_vec_spaces",
                "title": "Vector Spaces & The Subspace Test",
                "sequence_number": 1,
                "lecture_id": lecture_id,
                "lecture_title": "Lecture 1",
                "topic_id": "la1_t1",
                "summary": "Axiomatic structure of V and the 3-condition subspace verification.",
                "start_time": 0.0,
                "end_time": 225.0,
                "covered_concept_ids": ["la1_c1", "la1_c2"],
                "covered_definition_ids": ["la1_d1"],
                "covered_example_ids": ["la1_ex1"],
                "covered_equation_ids": [],
                "blocks": [
                    {
                        "block_id": "l1_b1",
                        "block_type": "callout",
                        "callout_kind": "note",
                        "title": "Offline Demo Provenance",
                        "text": lang_note,
                        "source_references": [_seg_ref(seg_ids, segs, 0)],
                    },
                    {
                        "block_id": "l1_b2",
                        "block_type": "definition",
                        "title": "Subspace Test (W <= V)",
                        "text": "Subset W of V is a subspace iff: (1) 0 is in W, (2) u + v is in W whenever u, v are in W, and (3) c * u is in W for any scalar c.",
                        "source_references": [_seg_ref(seg_ids, segs, 2)],
                    },
                    {
                        "block_id": "l1_b3",
                        "block_type": "solved_problem",
                        "title": "Worked Example 1: Plane Through the Origin",
                        "text": "Verify W = {(x, y, z) in R^3 : x - 2y + z = 0} is a subspace.",
                        "solved_problem": {
                            "problem_statement": "Show W = {(x, y, z) in R^3 : x - 2y + z = 0} is a subspace of R^3.",
                            "given_data": ["Ambient space V = R^3", "Condition: x - 2y + z = 0"],
                            "steps": [
                                "Zero vector check: 0 - 2(0) + 0 = 0 -> (0,0,0) in W.",
                                "Addition closure: (x1+x2) - 2(y1+y2) + (z1+z2) = (x1-2y1+z1) + (x2-2y2+z2) = 0 + 0 = 0.",
                                "Scalar closure: (cx) - 2(cy) + (cz) = c(x - 2y + z) = 0.",
                            ],
                            "final_answer": "W satisfies all 3 conditions and is a 2D subspace of R^3.",
                            "is_professor_provided": True,
                            "verification_status": "verified",
                        },
                        "source_references": [_seg_ref(seg_ids, segs, 3)],
                    },
                    {
                        "block_id": "l1_b4",
                        "block_type": "diagram_spec",
                        "title": "From Vector Space to Basis Flow",
                        "diagram": {
                            "diagram_id": "la1_diag1",
                            "title": "Vector Space Concept Progression",
                            "diagram_type": "flowchart",
                            "mermaid_code": (
                                "flowchart TD\n"
                                "A[Vector Space V] --> B[Subspace Closure Tests]\n"
                                "B --> C[Linear Independence]\n"
                                "C --> D[Minimal Basis & dim V]"
                            ),
                            "caption": "How closure, span, and independence combine into dimension.",
                            "concept_labels": [
                                "Vector Space V",
                                "Subspace",
                                "Linear Independence",
                                "Basis",
                            ],
                            "is_grounded": True,
                            "source_references": [_seg_ref(seg_ids, segs, 6)],
                        },
                        "source_references": [_seg_ref(seg_ids, segs, 6)],
                    },
                ],
                "subsections": [],
                "source_references": [_seg_ref(seg_ids, segs, 1), _seg_ref(seg_ids, segs, 2)],
            },
            {
                "section_id": "sec2_indep_basis",
                "title": "Linear Independence, Basis & Dimension",
                "sequence_number": 2,
                "lecture_id": lecture_id,
                "lecture_title": "Lecture 1",
                "topic_id": "la1_t3",
                "summary": "Homogeneous combination criterion, dependence test, and dim(V).",
                "start_time": 225.0,
                "end_time": 420.0,
                "covered_concept_ids": ["la1_c3", "la1_c4"],
                "covered_definition_ids": ["la1_d2"],
                "covered_example_ids": ["la1_ex2"],
                "covered_equation_ids": ["la1_eq1"],
                "blocks": [
                    {
                        "block_id": "l1_b5",
                        "block_type": "equation",
                        "title": "Linear Independence Equation",
                        "text": "Vectors v1, ..., vk are independent when only the zero coefficients solve the equation.",
                        "latex": "c_1 \\mathbf{v}_1 + c_2 \\mathbf{v}_2 + \\dots + c_k \\mathbf{v}_k = \\mathbf{0}",
                        "variables": {"c_i": "Scalar weight", "v_i": "Vector in V"},
                        "source_references": [_seg_ref(seg_ids, segs, 4)],
                    },
                    {
                        "block_id": "l1_b6",
                        "block_type": "solved_problem",
                        "title": "Worked Example 2: Linear Dependence Check",
                        "text": "Check {(1, 2, 0), (0, 1, 3), (1, 3, 3)}.",
                        "solved_problem": {
                            "problem_statement": "Is {(1, 2, 0), (0, 1, 3), (1, 3, 3)} linearly independent in R^3?",
                            "given_data": ["v1 = (1, 2, 0)", "v2 = (0, 1, 3)", "v3 = (1, 3, 3)"],
                            "steps": [
                                "Add v1 + v2 component-wise: (1+0, 2+1, 0+3) = (1, 3, 3) = v3.",
                                "Rewrite as 1*v1 + 1*v2 - 1*v3 = (0, 0, 0).",
                            ],
                            "final_answer": "Linearly dependent (coefficients 1, 1, -1 are non-zero).",
                            "is_professor_provided": True,
                            "verification_status": "verified",
                        },
                        "source_references": [_seg_ref(seg_ids, segs, 5)],
                    },
                    {
                        "block_id": "l1_b7",
                        "block_type": "comparison_table",
                        "title": "Spanning Set vs. Basis",
                        "table_headers": ["Property", "Spanning Set", "Basis"],
                        "table_rows": [
                            ["Generates entire V", "Yes", "Yes"],
                            ["Linearly independent", "Not required", "Required"],
                            ["Unique coordinates", "No", "Yes"],
                        ],
                        "source_references": [_seg_ref(seg_ids, segs, 6)],
                    },
                    {
                        "block_id": "l1_b8",
                        "block_type": "revision_flashcard",
                        "title": "Why is dim(R^n) well-defined?",
                        "answer": "Every basis of a finite-dimensional vector space V contains the exact same number of vectors, which defines dim(V).",
                        "source_references": [_seg_ref(seg_ids, segs, 6)],
                    },
                ],
                "subsections": [],
                "source_references": [_seg_ref(seg_ids, segs, 4), _seg_ref(seg_ids, segs, 6)],
            },
        ],
        "formula_sheet": [
            {
                "equation_id": "la1_eq1",
                "name": "Linear Independence Test",
                "latex": "c_1 \\mathbf{v}_1 + c_2 \\mathbf{v}_2 + \\dots + c_k \\mathbf{v}_k = \\mathbf{0}",
                "variables": {"c_i": "Scalar coefficients"},
                "conditions": "Independent iff c_1 = ... = c_k = 0",
                "verification_status": "verified",
                "source_references": [_seg_ref(seg_ids, segs, 4)],
            }
        ],
        "glossary": [
            {
                "definition_id": "la1_d1",
                "term": "Subspace",
                "definition": "Nonempty subset W <= V containing 0 and closed under vector addition and scalar multiplication.",
                "context": "Planes or lines passing through the origin.",
                "source_references": [_seg_ref(seg_ids, segs, 2)],
            },
            {
                "definition_id": "la1_d2",
                "term": "Basis",
                "definition": "A linearly independent set of vectors that spans V; its size equals dim(V).",
                "context": "Coordinates relative to a basis are always unique.",
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            },
        ],
        "exam_checklist": [
            "Always verify the zero vector 0 belongs to W first during a subspace check.",
            "Show non-trivial scalars c_i not all zero to prove linear dependence.",
        ],
        "quick_revision_summary": [
            "Subspace = 0 in W + closed under addition + closed under scaling.",
            "Basis = Linearly independent + Spans V; dim(R^n) = n.",
        ],
        "provider": DEMO_PROVIDER_ID,
        "model": DEMO_MODEL_ID,
    }
    return LectureNotesDocument.model_validate(doc).model_dump(mode="json")


def build_lecture_2_notes(
    *,
    lecture_id: str,
    source_id: str,
    analysis_id: str,
    seg_ids: list[str],
    language: str,
) -> dict[str, Any]:
    segs = LECTURE_2_SEGMENTS
    doc = {
        "title": "Lecture 2: Eigenvalues, Eigenvectors, Characteristic Equation & Matrix Transformations",
        "subtitle": "DEMO • Spectral Theory & Diagonalization (Deterministic Offline Notes)",
        "generation_mode": "professor",
        "language": language,
        "scope": "lecture",
        "lecture_id": lecture_id,
        "source_id": source_id,
        "analysis_id": analysis_id,
        "overview": (
            "Offline Demo Notice: Prepared from deterministic local course fixtures (not live external AI). "
            "Covers linear matrix transformations T(x) = Ax, characteristic equation det(A - lambda I) = 0, "
            "eigenspaces Null(A - lambda I), and diagonalization A = P D P^{-1}."
        ),
        "learning_objectives": [
            "Interpret T(x) = Ax geometrically and identify invariant eigendirections.",
            "Derive and solve det(A - lambda I) = 0.",
            "Compute eigenvectors via (A - lambda I)v = 0.",
            "Relate eigenspaces to subspaces and matrix diagonalization.",
        ],
        "table_of_contents": [
            {
                "section_id": "l2_sec1",
                "title": "Matrix Transformations & Characteristic Equation",
                "sequence_number": 1,
                "start_time": 0.0,
                "end_time": 245.0,
                "lecture_title": "Lecture 2",
            },
            {
                "section_id": "l2_sec2",
                "title": "Worked Eigenpair Derivation & Diagonalization",
                "sequence_number": 2,
                "start_time": 245.0,
                "end_time": 450.0,
                "lecture_title": "Lecture 2",
            },
        ],
        "sections": [
            {
                "section_id": "l2_sec1",
                "title": "Matrix Transformations & Characteristic Equation",
                "sequence_number": 1,
                "lecture_id": lecture_id,
                "lecture_title": "Lecture 2",
                "topic_id": "la2_t2",
                "summary": "Invariant directions A v = lambda v and det(A - lambda I) = 0.",
                "start_time": 0.0,
                "end_time": 245.0,
                "covered_concept_ids": ["la2_c1", "la2_c2", "la2_c3"],
                "covered_definition_ids": ["la2_d1", "la2_d2"],
                "covered_example_ids": [],
                "covered_equation_ids": ["la2_eq1"],
                "blocks": [
                    {
                        "block_id": "l2_b1",
                        "block_type": "definition",
                        "title": "Eigenvalue and Eigenvector",
                        "text": "A non-zero vector v is an eigenvector of square matrix A with eigenvalue lambda iff A v = lambda v.",
                        "source_references": [_seg_ref(seg_ids, segs, 2)],
                    },
                    {
                        "block_id": "l2_b2",
                        "block_type": "equation",
                        "title": "Characteristic Equation",
                        "text": "Non-zero solutions to (A - lambda I)v = 0 exist exactly when A - lambda I has zero determinant.",
                        "latex": "\\det(A - \\lambda I) = 0",
                        "variables": {
                            "A": "n x n matrix",
                            "lambda": "Scalar eigenvalue",
                            "I": "Identity matrix",
                        },
                        "source_references": [_seg_ref(seg_ids, segs, 3)],
                    },
                    {
                        "block_id": "l2_b3",
                        "block_type": "diagram_spec",
                        "title": "Eigenvalue Pipeline",
                        "diagram": {
                            "diagram_id": "la2_diag1",
                            "title": "Computing Eigenpairs and Diagonalization",
                            "diagram_type": "flowchart",
                            "mermaid_code": (
                                "flowchart TD\n"
                                "A[Matrix Transformation Ax] --> B[Characteristic Equation det A - lambda I = 0]\n"
                                "B --> C[Eigenvalues lambda]\n"
                                "C --> D[Eigenspace Null A - lambda I]\n"
                                "D --> E[Diagonalization P D P^-1]"
                            ),
                            "caption": "Step-by-step spectral workflow from matrix A to diagonal form.",
                            "concept_labels": [
                                "Matrix Transformation",
                                "Characteristic Equation",
                                "Eigenvalues",
                                "Eigenspace",
                            ],
                            "is_grounded": True,
                            "source_references": [_seg_ref(seg_ids, segs, 3)],
                        },
                        "source_references": [_seg_ref(seg_ids, segs, 3)],
                    },
                ],
                "subsections": [],
                "source_references": [_seg_ref(seg_ids, segs, 1), _seg_ref(seg_ids, segs, 3)],
            },
            {
                "section_id": "l2_sec2",
                "title": "Worked Eigenpair Derivation & Diagonalization",
                "sequence_number": 2,
                "lecture_id": lecture_id,
                "lecture_title": "Lecture 2",
                "topic_id": "la2_t3",
                "summary": "Solving [[4, 1], [2, 3]] and connecting eigenspaces to Lecture 1 subspaces.",
                "start_time": 245.0,
                "end_time": 450.0,
                "covered_concept_ids": ["la2_c4"],
                "covered_definition_ids": [],
                "covered_example_ids": ["la2_ex1", "la2_ex2"],
                "covered_equation_ids": [],
                "blocks": [
                    {
                        "block_id": "l2_b4",
                        "block_type": "solved_problem",
                        "title": "Worked Example: Eigenvalues & Eigenvectors of [[4, 1], [2, 3]]",
                        "text": "Find eigenvalues and corresponding eigenvectors.",
                        "solved_problem": {
                            "problem_statement": "Compute the eigenvalues and eigenvectors of A = [[4, 1], [2, 3]].",
                            "given_data": ["A = [[4, 1], [2, 3]]"],
                            "steps": [
                                "det([[4-lambda, 1], [2, 3-lambda]]) = (4-lambda)(3-lambda) - 2 = lambda^2 - 7*lambda + 10 = 0.",
                                "Factor to get (lambda - 5)(lambda - 2) = 0 -> lambda1 = 5, lambda2 = 2.",
                                "For lambda1 = 5: (A - 5I)v = [[-1, 1], [2, -2]] v = 0 -> v1 = (1, 1).",
                                "For lambda2 = 2: (A - 2I)v = [[2, 1], [2, 1]] v = 0 -> v2 = (1, -2).",
                            ],
                            "final_answer": "Eigenpairs (5, (1, 1)) and (2, (1, -2)); P = [[1, 1], [1, -2]].",
                            "is_professor_provided": True,
                            "verification_status": "verified",
                        },
                        "source_references": [
                            _seg_ref(seg_ids, segs, 4),
                            _seg_ref(seg_ids, segs, 5),
                        ],
                    },
                    {
                        "block_id": "l2_b5",
                        "block_type": "callout",
                        "callout_kind": "exam_tip",
                        "title": "Trace & Determinant Sanity Check",
                        "text": "Sum of eigenvalues = trace(A) = 4 + 3 = 7 = 5 + 2; product = det(A) = 12 - 2 = 10 = 5 * 2.",
                        "source_references": [_seg_ref(seg_ids, segs, 4)],
                    },
                    {
                        "block_id": "l2_b6",
                        "block_type": "revision_flashcard",
                        "title": "Why can't an eigenvector be the zero vector?",
                        "answer": "Because A*0 = lambda*0 holds trivially for every scalar lambda, so 0 provides no unique invariant direction.",
                        "source_references": [_seg_ref(seg_ids, segs, 2)],
                    },
                ],
                "subsections": [],
                "source_references": [_seg_ref(seg_ids, segs, 4), _seg_ref(seg_ids, segs, 6)],
            },
        ],
        "formula_sheet": [
            {
                "equation_id": "la2_eq1",
                "name": "Characteristic Equation",
                "latex": "\\det(A - \\lambda I) = 0",
                "variables": {"A": "n x n matrix", "lambda": "Eigenvalue"},
                "conditions": "Yields eigenvalues; solve (A - lambda I)v = 0 for non-zero eigenvectors.",
                "verification_status": "verified",
                "source_references": [_seg_ref(seg_ids, segs, 3)],
            }
        ],
        "glossary": [
            {
                "definition_id": "la2_d1",
                "term": "Eigenspace",
                "definition": "Subspace E_lambda = Null(A - lambda I) containing 0 and all eigenvectors for lambda.",
                "context": "Uses Lecture 1 subspace and null-space machinery.",
                "source_references": [_seg_ref(seg_ids, segs, 6)],
            }
        ],
        "exam_checklist": [
            "Double-check sum(lambda_i) == trace(A) and prod(lambda_i) == det(A).",
            "Confirm every computed eigenvector satisfies A v = lambda v.",
        ],
        "quick_revision_summary": [
            "Eigenvalues satisfy det(A - lambda I) = 0; eigenvectors solve (A - lambda I)v = 0.",
            "Diagonalizable iff A has n linearly independent eigenvectors forming a basis of R^n.",
        ],
        "provider": DEMO_PROVIDER_ID,
        "model": DEMO_MODEL_ID,
    }
    return LectureNotesDocument.model_validate(doc).model_dump(mode="json")


def build_combined_playlist_notes(
    *,
    source_id: str,
    lecture1_id: str,
    lecture2_id: str,
    lec1_seg_ids: list[str],
    lec2_seg_ids: list[str],
    language: str,
) -> dict[str, Any]:
    l1_notes = build_lecture_1_notes(
        lecture_id=lecture1_id,
        source_id=source_id,
        analysis_id="",
        seg_ids=lec1_seg_ids,
        language=language,
    )
    l2_notes = build_lecture_2_notes(
        lecture_id=lecture2_id,
        source_id=source_id,
        analysis_id="",
        seg_ids=lec2_seg_ids,
        language=language,
    )
    l1_sec = l1_notes["sections"][0]
    l2_sec = l2_notes["sections"][1]
    l1_sec["sequence_number"] = 1
    l2_sec["sequence_number"] = 2

    combined = {
        "title": "Linear Algebra — Complete Course Study Pack (DEMO)",
        "subtitle": "Combined Course Notes • Deterministic Offline Fixtures",
        "generation_mode": "detailed",
        "language": language,
        "scope": "playlist",
        "lecture_id": None,
        "source_id": source_id,
        "analysis_id": None,
        "overview": (
            "Combined course notes across Lecture 1 (Vector Spaces, Subspaces, Linear Independence & Basis) "
            "and Lecture 2 (Eigenvalues, Eigenvectors, Characteristic Equation & Matrix Transformations)."
        ),
        "learning_objectives": l1_notes["learning_objectives"][:2]
        + l2_notes["learning_objectives"][1:3],
        "table_of_contents": [
            {
                "section_id": l1_sec["section_id"],
                "title": l1_sec["title"],
                "sequence_number": 1,
                "start_time": l1_sec["start_time"],
                "end_time": l1_sec["end_time"],
                "lecture_title": "Lecture 1",
            },
            {
                "section_id": l2_sec["section_id"],
                "title": l2_sec["title"],
                "sequence_number": 2,
                "start_time": l2_sec["start_time"],
                "end_time": l2_sec["end_time"],
                "lecture_title": "Lecture 2",
            },
        ],
        "sections": [l1_sec, l2_sec],
        "formula_sheet": l1_notes["formula_sheet"] + l2_notes["formula_sheet"],
        "glossary": l1_notes["glossary"] + l2_notes["glossary"],
        "exam_checklist": l1_notes["exam_checklist"] + l2_notes["exam_checklist"],
        "quick_revision_summary": l1_notes["quick_revision_summary"]
        + l2_notes["quick_revision_summary"],
        "provider": DEMO_PROVIDER_ID,
        "model": DEMO_MODEL_ID,
    }
    return LectureNotesDocument.model_validate(combined).model_dump(mode="json")
