"""User persistence repository."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.project import Project
from app.db.models.user import User


class UserRepository:
    """Encapsulates SQLAlchemy queries for User records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower())
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        name: str,
        email: str,
        hashed_password: str,
        preferred_language: str = "en",
        onboarding_status: str = "not_started",
        onboarding_step: int = 0,
        onboarding_completed_at: datetime | None = None,
    ) -> User:
        user = User(
            name=name.strip(),
            email=email.strip().lower(),
            hashed_password=hashed_password,
            is_active=True,
            preferred_language=preferred_language,
            onboarding_status=onboarding_status,
            onboarding_step=onboarding_step,
            onboarding_completed_at=onboarding_completed_at,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def update_profile(
        self,
        user: User,
        *,
        name: str | None = None,
        preferred_language: str | None = None,
    ) -> User:
        if name is not None:
            user.name = name.strip()
        if preferred_language is not None:
            user.preferred_language = preferred_language
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def update_onboarding(
        self,
        user: User,
        *,
        status: str,
        step: int,
        preferred_language: str | None = None,
        completed_at: datetime | None = None,
    ) -> User:
        user.onboarding_status = status
        user.onboarding_step = step
        if preferred_language is not None:
            user.preferred_language = preferred_language
        if completed_at is not None:
            user.onboarding_completed_at = completed_at
        elif status != "completed":
            user.onboarding_completed_at = None
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def count_user_projects(self, user_id: UUID) -> tuple[int, bool]:
        total = int(
            self.db.scalar(
                select(func.count()).select_from(Project).where(Project.user_id == user_id)
            )
            or 0
        )
        has_demo = (
            self.db.scalar(
                select(Project.id)
                .where(Project.user_id == user_id, Project.is_demo.is_(True))
                .limit(1)
            )
            is not None
        )
        return total, has_demo
