# app/routes/__init__.py
from fastapi import APIRouter
from .routes import aurinko

api_router = APIRouter()
api_router.include_router(aurinko.router)