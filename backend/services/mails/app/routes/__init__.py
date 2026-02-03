# app/routes/__init__.py
from fastapi import APIRouter
from . import initial_sync
from . import accounts

api_router = APIRouter()
api_router.include_router(initial_sync.router)
api_router.include_router(accounts.router)