# app/db/prisma_client.py
import os
import logging
from prisma import Prisma

logger = logging.getLogger(__name__)

prisma = Prisma()

async def connect_db() -> None:
    logger.info(f"DATABASE_URL (os.getenv) = {os.getenv('DATABASE_URL')}")
    await prisma.connect()

async def disconnect_db() -> None:
    await prisma.disconnect()