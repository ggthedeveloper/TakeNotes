"""API v1 router registration."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    analyses,
    auth,
    backups,
    demo,
    exports,
    handwriting,
    health,
    insights,
    jobs,
    lectures,
    notes,
    projects,
    providers,
    rag,
    rag_conversations,
    revision,
    sources,
    study,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(demo.router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(providers.router)
api_v1_router.include_router(backups.router)
api_v1_router.include_router(sources.router)
api_v1_router.include_router(lectures.router)
api_v1_router.include_router(jobs.router)
api_v1_router.include_router(analyses.router)
api_v1_router.include_router(notes.router)
api_v1_router.include_router(handwriting.router)
api_v1_router.include_router(exports.router)
api_v1_router.include_router(exports.sources_export_router)
api_v1_router.include_router(rag.router)
api_v1_router.include_router(rag_conversations.router)
api_v1_router.include_router(study.router)
api_v1_router.include_router(revision.router)
api_v1_router.include_router(insights.router)
