from collections.abc import Sequence
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select

from backend.app.api.dependencies import CurrentCustomer, DatabaseSession
from backend.app.api.rate_limit import chat_rate_limiter
from backend.app.models import ChatConversation, ChatMessage
from backend.app.schemas.chat import (
    ChatHistoryResponse,
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
)
from backend.app.services import gemini
from backend.app.services.knowledge import retrieve_knowledge_context

router = APIRouter(prefix="/api/v1", tags=["chat"])
MAX_CONTEXT_MESSAGES = 10
MAX_DISPLAY_MESSAGES = 50


def enforce_chat_rate_limit(customer: CurrentCustomer) -> None:
    retry_after = chat_rate_limiter.retry_after(customer.id)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="You have sent too many messages. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


@router.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(enforce_chat_rate_limit)],
)
async def send_chat_message(
    payload: ChatRequest,
    customer: CurrentCustomer,
    session: DatabaseSession,
    response: Response,
) -> ChatResponse:
    conversation: ChatConversation | None = None
    if payload.conversation_id is not None:
        conversation = session.scalar(
            select(ChatConversation).where(
                ChatConversation.id == str(payload.conversation_id),
                ChatConversation.user_id == customer.id,
            )
        )
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")

    history: Sequence[tuple[str, str]] = ()
    if conversation is not None:
        messages = session.scalars(
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation.id)
            .order_by(ChatMessage.id.desc())
            .limit(MAX_CONTEXT_MESSAGES)
        ).all()
        history = tuple((item.role, item.content) for item in reversed(messages))

    knowledge_context = await retrieve_knowledge_context(
        payload.message,
        customer_id=customer.id,
    )
    try:
        reply = await gemini.generate_reply(
            payload.message,
            history=history,
            knowledge_context=knowledge_context,
        )
    except gemini.GeminiUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except gemini.GeminiTimeoutError as error:
        raise HTTPException(
            status_code=504,
            detail="The AI support service took too long to respond. Please retry.",
            headers={"Retry-After": "2"},
        ) from error
    except gemini.GeminiProviderError as error:
        raise HTTPException(
            status_code=503,
            detail="The AI support service is temporarily unavailable. Please try again.",
            headers={"Retry-After": "5"},
        ) from error

    if conversation is None:
        conversation = ChatConversation(id=str(uuid4()), user_id=customer.id)
        session.add(conversation)

    session.add_all(
        [
            ChatMessage(
                conversation_id=conversation.id,
                role="user",
                content=payload.message,
            ),
            ChatMessage(
                conversation_id=conversation.id,
                role="model",
                content=reply,
            ),
        ]
    )
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return ChatResponse(conversation_id=UUID(conversation.id), reply=reply)


@router.get("/chat/{conversation_id}", response_model=ChatHistoryResponse)
def read_chat_history(
    conversation_id: UUID,
    customer: CurrentCustomer,
    session: DatabaseSession,
    response: Response,
) -> ChatHistoryResponse:
    conversation = session.scalar(
        select(ChatConversation).where(
            ChatConversation.id == str(conversation_id),
            ChatConversation.user_id == customer.id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    messages = session.scalars(
        select(ChatMessage)
        .where(ChatMessage.conversation_id == conversation.id)
        .order_by(ChatMessage.id.desc())
        .limit(MAX_DISPLAY_MESSAGES)
    ).all()
    messages.reverse()
    response.headers["Cache-Control"] = "no-store"
    return ChatHistoryResponse(
        conversation_id=conversation_id,
        messages=[
            ChatMessageResponse(role=message.role, content=message.content)
            for message in messages
        ],
    )
