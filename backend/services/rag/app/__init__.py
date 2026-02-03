# app/routes/__init__.py
from fastapi import APIRouter
from .routes import ai

api_router = APIRouter()
api_router.include_router(ai.router)