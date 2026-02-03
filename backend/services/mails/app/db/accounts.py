from prisma.errors import PrismaError
from app.db.prisma_client import prisma as db

import logging

logger = logging.getLogger(__name__)

async def getAccount(accountId, userId):
    try:
        account = await db.account.find_unique(
                        where = {
                            "id": accountId, 
                            "userId": userId
                    })
        return account
    except PrismaError:
        logger.error("Database error while fetching account", exc_info=True)
        raise PrismaError

async def getAccountByToken(token):
    try:
        account = await db.account.find_unique(
                        where = {
                            "accessToken": token
                    })
        return account
    except PrismaError:
        logger.error("Database error while fetching account by token", exc_info=True)
        raise PrismaError

async def updateAccount(account_id, deltaToken):
    try:
        logger.info(f"Updating Account ID {account_id} with Delta Token {deltaToken}")
        account = await db.account.update(
            where={
                "id": account_id
            },
            data={
                "nextDeltaToken": deltaToken
            }
        )
        logger.info(f"Created/Updated New Account -")
        return account
    except PrismaError:
        logger.error("Database error while creating/updating account", exc_info=True)
        raise PrismaError