import logging

from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import get_current_user
from app.config.settings import get_settings
from app.gemini_client import create_gemini_client
from app.schemas.models import ChatRequest, ChatResponse


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    _current_user: dict = Depends(get_current_user),
) -> ChatResponse:
    settings = get_settings()
    if not settings.gemini_api_key.strip():
        raise HTTPException(
            status_code=503,
            detail="AI chat is unavailable because GEMINI_API_KEY is not configured.",
        )

    history = "\n".join(
        f"{'User' if item.role == 'user' else 'Assistant'}: {item.content}"
        for item in request.history[-10:]
    )
    prompt = (
        "You are OPPTRIX AI, a concise business intelligence assistant. "
        "Help users discover businesses, evaluate leads, start research, and understand scoring. "
        "Be practical and avoid unsupported claims.\n\n"
        f"{history}\nUser: {request.message}\nAssistant:"
    )

    try:
        client = create_gemini_client(settings.gemini_api_key.strip())
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
        )
        answer = (response.text or "").strip()
        if not answer:
            raise ValueError("Gemini returned an empty response.")
        return ChatResponse(message=answer)
    except Exception as exc:
        logger.error("Gemini chat request failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="The AI assistant could not complete this request.",
        ) from exc
