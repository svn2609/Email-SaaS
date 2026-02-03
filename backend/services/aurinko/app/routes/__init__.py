# app/routes/__init__.py
from fastapi import APIRouter
from . import aurinko

api_router = APIRouter()
api_router.include_router(aurinko.router)