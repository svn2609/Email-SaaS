# app/routes/__init__.py
from fastapi import APIRouter
from .routes import initial_sync
from .routes import accounts

api_router = APIRouter()
api_router.include_router(initial_sync.router)
api_router.include_router(accounts.router)