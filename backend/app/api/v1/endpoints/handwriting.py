"""Phase 5 Personalized Handwriting & Handwritten Notes Rendering endpoints."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Response, UploadFile, status

from app.api.dependencies import get_current_user, get_handwriting_service
from app.db.models.user import User
from app.middleware.rate_limit import enforce_ingestion_rate_limit
from app.schemas.common import PaginatedResponse
from app.schemas.handwriting import (
    GenerateFontStartResponse,
    HandwritingGlyphResponse,
    HandwritingGlyphUpdateRequest,
    HandwritingJobResponse,
    HandwritingProfileCreateRequest,
    HandwritingProfileResponse,
    HandwritingProfileUpdateRequest,
    HandwritingProfileVersionResponse,
    HandwrittenRenderResponse,
    HandwrittenRenderStartResponse,
    ProfilePreviewRequest,
    ProfilePreviewResponse,
    ReadyMadeFontResponse,
    RenderRequest,
    SampleUploadResponse,
)
from app.services.handwriting_service import HandwritingService

router = APIRouter(prefix="/handwriting", tags=["Handwriting Engine & Rendering"])


@router.get(
    "/fonts",
    response_model=list[ReadyMadeFontResponse],
    summary="List license-verified ready-made handwriting styles",
)
def list_fonts(
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> list[ReadyMadeFontResponse]:
    _ = current_user
    return [
        ReadyMadeFontResponse(
            font_id=f.font_id,
            font_name=f.font_name,
            font_category=f.font_category,
            license_name=f.license_name,
            attribution=f.attribution,
            supported_languages=f.supported_languages,
            supported_glyphs=f.supported_glyphs,
            supports_devanagari=f.supports_devanagari,
            supports_math_symbols=f.supports_math_symbols,
            preview_image=f.preview_image,
            is_active=f.is_active,
        )
        for f in service.list_ready_made_fonts()
    ]


@router.get(
    "/fonts/{font_id}/preview",
    summary="Render PNG sample preview for a ready-made handwriting font",
)
def preview_ready_made_font(
    font_id: str,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> Response:
    _ = current_user
    png_bytes = service.get_ready_made_preview(font_id)
    return Response(content=png_bytes, media_type="image/png")


@router.get(
    "/templates/{language}",
    summary="Download A4 printable handwriting sample sheet PDF",
)
def download_sample_template(
    language: str,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> Response:
    _ = current_user
    pdf_bytes = service.get_sample_template_pdf(language)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="handwriting_template_{language}.pdf"'
        },
    )


@router.post(
    "/profiles",
    response_model=HandwritingProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new My Handwriting profile",
)
def create_handwriting_profile(
    payload: HandwritingProfileCreateRequest,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> HandwritingProfileResponse:
    profile = service.create_profile(
        user_id=current_user.id,
        profile_name=payload.profile_name,
        language=payload.language,
    )
    return HandwritingProfileResponse.model_validate(profile)


@router.get(
    "/profiles",
    response_model=PaginatedResponse[HandwritingProfileResponse],
    summary="List authenticated user's handwriting profiles",
)
def list_handwriting_profiles(
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> PaginatedResponse[HandwritingProfileResponse]:
    items, total = service.list_profiles(user_id=current_user.id)
    return PaginatedResponse(
        items=[HandwritingProfileResponse.model_validate(p) for p in items],
        total=total,
        limit=50,
        offset=0,
    )


@router.get(
    "/profiles/{profile_id}",
    response_model=HandwritingProfileResponse,
    summary="Get an owned handwriting profile",
)
def get_handwriting_profile(
    profile_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> HandwritingProfileResponse:
    profile = service.get_owned_profile(profile_id=profile_id, user_id=current_user.id)
    return HandwritingProfileResponse.model_validate(profile)


@router.patch(
    "/profiles/{profile_id}",
    response_model=HandwritingProfileResponse,
    summary="Rename or approve a handwriting profile",
)
def update_handwriting_profile(
    profile_id: UUID,
    payload: HandwritingProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> HandwritingProfileResponse:
    profile = service.update_profile(
        user_id=current_user.id,
        profile_id=profile_id,
        profile_name=payload.profile_name,
        is_approved=payload.is_approved,
    )
    return HandwritingProfileResponse.model_validate(profile)


@router.delete(
    "/profiles/{profile_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Permanently delete a handwriting profile and all stored samples/fonts",
)
def delete_handwriting_profile(
    profile_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> None:
    service.delete_profile(user_id=current_user.id, profile_id=profile_id)


@router.post(
    "/profiles/{profile_id}/samples",
    response_model=SampleUploadResponse,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Upload handwriting sample PNG/JPEG/PDF and extract character glyphs",
)
async def upload_handwriting_samples(
    profile_id: UUID,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> SampleUploadResponse:
    raw_uploads: list[tuple[str, bytes]] = []
    for f in files:
        raw_uploads.append((f.filename or "sample.png", await f.read()))
    profile, glyphs, q_score, sharp, missing, warnings = service.upload_samples(
        user_id=current_user.id,
        profile_id=profile_id,
        uploads=raw_uploads,
    )
    return SampleUploadResponse(
        profile=HandwritingProfileResponse.model_validate(profile),
        glyphs=[HandwritingGlyphResponse.model_validate(g) for g in glyphs],
        sample_quality_score=q_score,
        sharpness_score=sharp,
        missing_characters=missing,
        warnings=warnings,
    )


@router.get(
    "/profiles/{profile_id}/glyphs",
    response_model=list[HandwritingGlyphResponse],
    summary="List extracted glyph candidates for mapping review",
)
def list_profile_glyphs(
    profile_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> list[HandwritingGlyphResponse]:
    glyphs = service.list_glyphs(user_id=current_user.id, profile_id=profile_id)
    return [HandwritingGlyphResponse.model_validate(g) for g in glyphs]


@router.get(
    "/glyphs/{glyph_id}/image",
    summary="Fetch extracted PNG bitmap for an owned glyph",
)
def get_glyph_image(
    glyph_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> Response:
    png_bytes = service.get_glyph_image_bytes(user_id=current_user.id, glyph_id=glyph_id)
    return Response(content=png_bytes, media_type="image/png")


@router.patch(
    "/glyphs/{glyph_id}",
    response_model=HandwritingGlyphResponse,
    summary="Correct or confirm character mapping for an extracted glyph",
)
def update_glyph_mapping(
    glyph_id: UUID,
    payload: HandwritingGlyphUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> HandwritingGlyphResponse:
    glyph = service.update_glyph_mapping(
        user_id=current_user.id,
        glyph_id=glyph_id,
        character=payload.character,
        is_verified=payload.is_verified,
    )
    return HandwritingGlyphResponse.model_validate(glyph)


@router.post(
    "/profiles/{profile_id}/generate-font",
    response_model=GenerateFontStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Compile verified user glyphs into a personalized TTF font",
)
def generate_personal_font(
    profile_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> GenerateFontStartResponse:
    profile, job = service.start_font_generation(
        user_id=current_user.id,
        profile_id=profile_id,
        background_tasks=background_tasks,
    )
    return GenerateFontStartResponse(
        profile=HandwritingProfileResponse.model_validate(profile),
        job=HandwritingJobResponse.model_validate(job),
    )


@router.post(
    "/profiles/{profile_id}/preview",
    response_model=ProfilePreviewResponse,
    summary="Render custom sample text using generated personal font with missing-glyph audit",
)
def preview_personal_font(
    profile_id: UUID,
    payload: ProfilePreviewRequest,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> ProfilePreviewResponse:
    return service.preview_custom_profile(
        user_id=current_user.id,
        profile_id=profile_id,
        sample_text=payload.sample_text,
    )


@router.get(
    "/profiles/{profile_id}/preview-image",
    summary="Retrieve stored PNG preview image for a compiled profile",
)
def get_profile_preview_image(
    profile_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> Response:
    png_bytes = service.get_profile_preview_png(user_id=current_user.id, profile_id=profile_id)
    return Response(content=png_bytes, media_type="image/png")


@router.get(
    "/profiles/{profile_id}/versions",
    response_model=list[HandwritingProfileVersionResponse],
    summary="List immutable font compilation versions for a profile",
)
def list_profile_versions(
    profile_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> list[HandwritingProfileVersionResponse]:
    versions = service.list_profile_versions(user_id=current_user.id, profile_id=profile_id)
    return [HandwritingProfileVersionResponse.model_validate(v) for v in versions]


@router.post(
    "/notes/{document_id}/render",
    response_model=HandwrittenRenderStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_ingestion_rate_limit)],
    summary="Render a Phase 4 NotesDocument into multi-page handwritten PNGs and PDF",
)
def render_notes_handwritten(
    document_id: UUID,
    payload: RenderRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> HandwrittenRenderStartResponse:
    render, job = service.start_document_render(
        user_id=current_user.id,
        document_id=document_id,
        config=payload.config,
        background_tasks=background_tasks,
    )
    return HandwrittenRenderStartResponse(
        render=HandwrittenRenderResponse.model_validate(render),
        job=HandwritingJobResponse.model_validate(job),
    )


@router.get(
    "/notes/{document_id}/renders",
    response_model=list[HandwrittenRenderResponse],
    summary="List handwritten renders created for a notes document",
)
def list_document_renders(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> list[HandwrittenRenderResponse]:
    renders = service.list_renders_for_document(user_id=current_user.id, document_id=document_id)
    return [HandwrittenRenderResponse.model_validate(r) for r in renders]


@router.get(
    "/renders/{render_id}",
    response_model=HandwrittenRenderResponse,
    summary="Inspect handwritten render status and fallback summary",
)
def get_render_status(
    render_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> HandwrittenRenderResponse:
    render = service.get_owned_render(render_id=render_id, user_id=current_user.id)
    return HandwrittenRenderResponse.model_validate(render)


@router.get(
    "/renders/{render_id}/pages/{page_number}",
    summary="Fetch rendered handwritten PNG page image (1-based)",
)
def get_rendered_page(
    render_id: UUID,
    page_number: int,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> Response:
    png_bytes = service.get_render_page_png(
        user_id=current_user.id,
        render_id=render_id,
        page_number=page_number,
    )
    return Response(content=png_bytes, media_type="image/png")


@router.get(
    "/renders/{render_id}/pdf",
    summary="Download multi-page handwritten PDF document",
)
def download_rendered_pdf(
    render_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> Response:
    pdf_bytes = service.get_render_pdf(user_id=current_user.id, render_id=render_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="handwritten_{render_id}.pdf"'},
    )


@router.get(
    "/jobs/{job_id}",
    response_model=HandwritingJobResponse,
    summary="Inspect progress of a handwriting font generation or render job",
)
def get_handwriting_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    service: HandwritingService = Depends(get_handwriting_service),
) -> HandwritingJobResponse:
    job = service.get_owned_job(job_id=job_id, user_id=current_user.id)
    return HandwritingJobResponse.model_validate(job)
