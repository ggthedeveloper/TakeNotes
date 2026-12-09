"""Deterministic safe math and derivation verification without step fabrication."""

from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass

from app.notes.schemas import (
    ContentBlock,
    LectureNotesDocument,
    SolvedProblemData,
    VerificationStatus,
)

_SAFE_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS = {
    "abs": abs,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "pow": pow,
    "round": round,
}

_SAFE_CONSTANTS = {
    "pi": math.pi,
    "e": math.e,
}

_INCOMPLETE_MARKERS = (
    "omitted",
    "left as an exercise",
    "skip intermediate",
    "...",
    "todo",
    "missing step",
)


@dataclass(frozen=True)
class MathCheckResult:
    status: VerificationStatus
    note: str


def normalize_latex_to_expr(raw: str) -> str:
    """Convert common LaTeX math constructs into Python-evaluable arithmetic syntax."""
    expr = raw.strip().strip("$")
    expr = expr.replace("\\left", "").replace("\\right", "")
    expr = expr.replace("\\cdot", "*").replace("\\times", "*")
    expr = expr.replace("×", "*").replace("÷", "/").replace("−", "-")
    # Convert \frac{a}{b} iteratively for simple nested expressions.
    frac_pattern = re.compile(r"\\frac\{([^{}]+)\}\{([^{}]+)\}")
    for _ in range(5):
        updated = frac_pattern.sub(r"((\1)/(\2))", expr)
        if updated == expr:
            break
        expr = updated
    expr = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", expr)
    expr = re.sub(r"\\(sin|cos|tan|log|exp)\b", r"\1", expr)
    expr = expr.replace("^", "**")
    expr = expr.replace("{", "(").replace("}", ")")
    return expr.strip()


def safe_eval_numeric(expr: str, env: dict[str, float] | None = None) -> float | None:
    """Safely evaluate a pure arithmetic expression using AST whitelisting."""
    cleaned = normalize_latex_to_expr(expr)
    if not cleaned:
        return None
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError:
        return None

    variables = dict(_SAFE_CONSTANTS)
    if env:
        variables.update(env)

    def _eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id in variables:
                return float(variables[node.id])
            raise ValueError(f"Unbound symbol: {node.id}")
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINARY_OPS:
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("Exponent out of safe bounds")
            return float(_SAFE_BINARY_OPS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
            return float(_SAFE_UNARY_OPS[type(node.op)](_eval_node(node.operand)))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _SAFE_FUNCS
            and not node.keywords
        ):
            args = [_eval_node(arg) for arg in node.args]
            return float(_SAFE_FUNCS[node.func.id](*args))
        raise ValueError("Unsupported AST node in mathematical expression")

    try:
        result = _eval_node(tree)
    except (ValueError, ZeroDivisionError, OverflowError, TypeError):
        return None
    if math.isnan(result) or math.isinf(result):
        return None
    return result


def verify_equation_expression(
    expression: str,
    env: dict[str, float] | None = None,
    tolerance: float = 1e-6,
) -> MathCheckResult:
    """Verify an equality expression without inventing missing context."""
    text = expression.strip()
    if not text:
        return MathCheckResult(
            status="incomplete",
            note="Equation expression is empty.",
        )

    if "=" not in text:
        val = safe_eval_numeric(text, env=env)
        if val is not None:
            return MathCheckResult(
                status="verified",
                note=f"Expression numerically evaluates to {val:g}.",
            )
        return MathCheckResult(
            status="unverified",
            note="Symbolic expression preserved as presented in lecture.",
        )

    parts = [p.strip() for p in text.split("=")]
    if any(not p for p in parts):
        return MathCheckResult(
            status="incomplete",
            note="Equality contains an empty side and was not auto-completed.",
        )

    evaluated: list[float | None] = [safe_eval_numeric(part, env=env) for part in parts]
    if all(val is not None for val in evaluated):
        nums = [val for val in evaluated if val is not None]
        baseline = nums[0]
        for candidate in nums[1:]:
            scale = max(1.0, abs(baseline), abs(candidate))
            if abs(baseline - candidate) > tolerance * scale:
                return MathCheckResult(
                    status="conflict",
                    note=(
                        f"Numerical equality mismatch detected ({baseline:g} != {candidate:g}). "
                        "Original expression retained for review."
                    ),
                )
        return MathCheckResult(
            status="verified",
            note="Numerical equality verified deterministically.",
        )

    return MathCheckResult(
        status="unverified",
        note="Symbolic equation preserved without speculative substitution.",
    )


def verify_derivation_steps(steps: list[str]) -> MathCheckResult:
    """Check derivation completeness and numeric step consistency without fabricating steps."""
    cleaned_steps = [step.strip() for step in steps if step.strip()]
    if not cleaned_steps:
        return MathCheckResult(
            status="incomplete",
            note="Derivation has no recorded steps in the lecture source.",
        )

    for step in cleaned_steps:
        lower = step.lower()
        if any(marker in lower for marker in _INCOMPLETE_MARKERS):
            return MathCheckResult(
                status="incomplete",
                note="Derivation contains omitted or incomplete intermediate steps.",
            )

    if len(cleaned_steps) == 1:
        return MathCheckResult(
            status="incomplete",
            note="Only a single derivation step was recorded; intermediate steps not fabricated.",
        )

    verified_count = 0
    for step in cleaned_steps:
        if "=" in step:
            check = verify_equation_expression(step)
            if check.status == "conflict":
                return check
            if check.status == "verified":
                verified_count += 1

    if verified_count > 0:
        return MathCheckResult(
            status="verified",
            note="Recorded derivation steps checked with no numerical conflicts.",
        )
    return MathCheckResult(
        status="unverified",
        note="Symbolic derivation steps preserved in teaching sequence.",
    )


def verify_solved_problem(problem: SolvedProblemData) -> SolvedProblemData:
    """Verify solved problem steps and final answer without inventing omitted work."""
    cleaned_steps = [s.strip() for s in problem.steps if s.strip()]
    if not cleaned_steps:
        return problem.model_copy(
            update={
                "verification_status": "incomplete",
                "verification_note": "No solution steps recorded in transcript.",
            }
        )

    for step in cleaned_steps:
        if any(marker in step.lower() for marker in _INCOMPLETE_MARKERS):
            return problem.model_copy(
                update={
                    "verification_status": "incomplete",
                    "verification_note": "Solution references omitted steps.",
                }
            )
        if "=" in step:
            check = verify_equation_expression(step)
            if check.status == "conflict":
                return problem.model_copy(
                    update={
                        "verification_status": "conflict",
                        "verification_note": check.note,
                    }
                )

    if problem.final_answer and "=" in problem.final_answer:
        answer_check = verify_equation_expression(problem.final_answer)
        if answer_check.status in {"conflict", "verified"}:
            return problem.model_copy(
                update={
                    "verification_status": answer_check.status,
                    "verification_note": answer_check.note,
                }
            )

    last_step = cleaned_steps[-1]
    if "=" in last_step:
        last_check = verify_equation_expression(last_step)
        if last_check.status == "verified":
            return problem.model_copy(
                update={
                    "verification_status": "verified",
                    "verification_note": last_check.note,
                }
            )

    return problem.model_copy(
        update={
            "verification_status": "unverified",
            "verification_note": "Symbolic/conceptual solution steps preserved from lecture.",
        }
    )


def _verify_block(block: ContentBlock) -> tuple[ContentBlock, int]:
    """Verify a single content block and return updated block plus unverified/conflict count."""
    unverified_issues = 0
    if block.block_type == "equation":
        expr = block.latex or block.text
        res = verify_equation_expression(expr)
        if res.status in {"conflict", "incomplete"}:
            unverified_issues += 1
        return (
            block.model_copy(
                update={
                    "verification_status": res.status,
                    "verification_note": res.note,
                }
            ),
            unverified_issues,
        )

    if block.block_type == "derivation":
        res = verify_derivation_steps(block.steps)
        if res.status in {"conflict", "incomplete"}:
            unverified_issues += 1
        return (
            block.model_copy(
                update={
                    "verification_status": res.status,
                    "verification_note": res.note,
                }
            ),
            unverified_issues,
        )

    if block.block_type == "solved_problem" and block.solved_problem is not None:
        verified_problem = verify_solved_problem(block.solved_problem)
        if verified_problem.verification_status in {"conflict", "incomplete"}:
            unverified_issues += 1
        return (
            block.model_copy(
                update={
                    "solved_problem": verified_problem,
                    "verification_status": verified_problem.verification_status,
                    "verification_note": verified_problem.verification_note,
                }
            ),
            unverified_issues,
        )

    return block, 0


def verify_notes_document_math(document: LectureNotesDocument) -> tuple[LectureNotesDocument, int]:
    """Run deterministic verification across all equations, derivations, and solved problems."""
    issue_count = 0
    updated_sections = []
    for section in document.sections:
        sec_blocks = []
        for block in section.blocks:
            vb, delta = _verify_block(block)
            issue_count += delta
            sec_blocks.append(vb)
        updated_subs = []
        for sub in section.subsections:
            sub_blocks = []
            for block in sub.blocks:
                vb, delta = _verify_block(block)
                issue_count += delta
                sub_blocks.append(vb)
            updated_subs.append(sub.model_copy(update={"blocks": sub_blocks}))
        updated_sections.append(
            section.model_copy(update={"blocks": sec_blocks, "subsections": updated_subs})
        )

    updated_formulas = []
    for entry in document.formula_sheet:
        res = verify_equation_expression(entry.latex)
        if res.status in {"conflict", "incomplete"}:
            issue_count += 1
        updated_formulas.append(entry.model_copy(update={"verification_status": res.status}))

    return (
        document.model_copy(
            update={"sections": updated_sections, "formula_sheet": updated_formulas}
        ),
        issue_count,
    )
