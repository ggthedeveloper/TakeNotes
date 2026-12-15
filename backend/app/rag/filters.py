"""Ownership-enforced retrieval filter validation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.source import Source


@dataclass(frozen=True)
class RetrievalFilters:
    """Validated, user-owned scope filters for retrieval queries."""

    user_id: uuid.UUID
    project_ids: list[uuid.UUID] = field(default_factory=list)
    source_ids: list[uuid.UUID] = field(default_factory=list)
    lecture_ids: list[uuid.UUID] = field(default_factory=list)


def _dedupe_uuids(values: list[uuid.UUID] | None) -> list[uuid.UUID]:
    if not values:
        return []
    seen: set[uuid.UUID] = set()
    out: list[uuid.UUID] = []
    for item in values:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def validate_retrieval_filters(
    db: Session,
    *,
    user_id: uuid.UUID,
    project_ids: list[uuid.UUID] | None = None,
    source_ids: list[uuid.UUID] | None = None,
    lecture_ids: list[uuid.UUID] | None = None,
) -> RetrievalFilters:
    """Verify every requested course, source, and lecture filter belongs to user_id.

    Raises NotFoundError without disclosing whether an unauthorized resource exists.
    """
    clean_projects = _dedupe_uuids(project_ids)
    clean_sources = _dedupe_uuids(source_ids)
    clean_lectures = _dedupe_uuids(lecture_ids)

    if clean_projects:
        owned_projects = set(
            db.scalars(
                select(Project.id).where(
                    Project.user_id == user_id,
                    Project.id.in_(clean_projects),
                )
            )
        )
        if len(owned_projects) != len(clean_projects):
            raise NotFoundError("Requested course filter was not found.")

    if clean_sources:
        owned_sources = set(
            db.scalars(
                select(Source.id).where(
                    Source.user_id == user_id,
                    Source.id.in_(clean_sources),
                )
            )
        )
        if len(owned_sources) != len(clean_sources):
            raise NotFoundError("Requested source filter was not found.")

    if clean_lectures:
        owned_lectures = set(
            db.scalars(
                select(Lecture.id)
                .join(Source, Lecture.source_id == Source.id)
                .where(
                    Source.user_id == user_id,
                    Lecture.id.in_(clean_lectures),
                )
            )
        )
        if len(owned_lectures) != len(clean_lectures):
            raise NotFoundError("Requested lecture filter was not found.")

    return RetrievalFilters(
        user_id=user_id,
        project_ids=clean_projects,
        source_ids=clean_sources,
        lecture_ids=clean_lectures,
    )
