"""Project management business service with ownership enforcement."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, NotFoundError
from app.db.models.project import Project
from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreateRequest


class ProjectService:
    """Enforces ownership rules and coordinates project persistence."""

    def __init__(self, db: Session) -> None:
        self.projects = ProjectRepository(db)

    def list_user_projects(
        self,
        *,
        user_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Project], int]:
        return self.projects.list_for_user(user_id=user_id, limit=limit, offset=offset)

    def create_project(self, *, user_id: UUID, payload: ProjectCreateRequest) -> Project:
        return self.projects.create(
            user_id=user_id,
            title=payload.title,
            description=payload.description,
            source_type=payload.source_type,
            source_url=payload.source_url,
        )

    def get_owned_project(self, *, project_id: UUID, user_id: UUID) -> Project:
        project = self.projects.get_by_id(project_id)
        if project is None:
            raise NotFoundError("Project not found.")
        if project.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this project.")
        return project

    def delete_owned_project(self, *, project_id: UUID, user_id: UUID) -> None:
        project = self.get_owned_project(project_id=project_id, user_id=user_id)
        self.projects.delete(project)
