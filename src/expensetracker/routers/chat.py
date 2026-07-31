"""Intelligent assistant endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.database import get_db
from expensetracker.deps import get_current_user
from expensetracker.schemas import ChatRequest, ChatResponse
from expensetracker.services import chat_service

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, summary="Ask the finance assistant")
def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> ChatResponse:
    return chat_service.answer(db, user, payload.message)
