from app.db.prisma_client import prisma as db
from prisma.errors import PrismaError

import logging

logger = logging.getLogger(__name__)

async def createUser(data):
    try:
        user = await db.user.create(
            data= {
                "emailAddress": data["emailAddress"],
                "firstName": data["firstName"],
                "lastName": data["lastName"],
                "imageUrl": data["imageUrl"],
                "id": data["id"],
                "role": "user"
            }  
        )
        logger.info(f"Created New User - {user}")
        return user
    except PrismaError:
        logger.error("Database error while creating user", exc_info=True)
        raise PrismaError

async def getUser(userId):
    try:
        user = await db.user.find_unique(where={"id": userId})
        logger.info(f"Fetching User Details- {user}")
        return user
    except PrismaError:
        logger.error("Database error while fetching user", exc_info=True)
        raise PrismaError
