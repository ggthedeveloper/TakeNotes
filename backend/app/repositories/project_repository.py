"""Project persistence repository."""

from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models.project import Project


class ProjectRepository:
    """Encapsulates SQLAlchemy queries for Project records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, project_id: UUID) -> Project | None:
        return self.db.get(Project, project_id)

    def list_for_user(
        self,
        *,
        user_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Project], int]:
        count_stmt = select(func.count()).select_from(Project).where(Project.user_id == user_id)
        total = int(self.db.scalar(count_stmt) or 0)

        stmt = (
            select(Project)
            .where(Project.user_id == user_id)
            .order_by(desc(Project.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total

    def create(
        self,
        *,
        user_id: UUID,
        title: str,
        description: str | None = None,
        source_type: str | None = None,
        source_url: str | None = None,
    ) -> Project:
        project = Project(
            user_id=user_id,
            title=title.strip(),
            description=description.strip() if description else None,
            status="draft",
            source_type=source_type,
            source_url=source_url,
        )
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete(self, project: Project) -> None:
        self.db.delete(project)
        self.db.commit()
