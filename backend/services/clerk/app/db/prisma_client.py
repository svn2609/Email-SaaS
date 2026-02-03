# app/db/prisma_client.py
from prisma import Prisma
import os
import logging
logger = logging.getLogger(__name__)


prisma = Prisma()

async def connect_db() -> None:
    logger.info(f"DATABASE_URL (os.getenv) = {os.getenv('DATABASE_URL')}")
    await prisma.connect()

async def disconnect_db() -> None:
    await prisma.disconnect()