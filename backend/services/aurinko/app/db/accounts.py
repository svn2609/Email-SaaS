from prisma.errors import PrismaError
from app.db.prisma_client import prisma as db

import logging

logger = logging.getLogger(__name__)

async def getUserDetails(emailAddress):
    try:
        user = await db.user.find_unique(where={"emailAddress": emailAddress})
        return user.id if user else None
    except PrismaError:
        logger.error("Database error while fetching user", exc_info=True)
        raise PrismaError

async def updateAccunt(account_id, data, user_id):
    access_token = data['access_token']
    account_details = data['account_details']
    # user_id = await getUserDetails(account_details["email"])
    try:
        print("Hií")
        print({
                    "id": account_id,
                    "userId": user_id,
                    "emailAddress": account_details["email"],
                    "name": account_details["name"],
                    "accessToken": access_token,
                    "provider": "AURINKO",
                })
        account = await db.account.upsert(
            where={"id": account_id},
            data={
                "update": {
                    "accessToken": access_token,
                },
                "create": {
                    "id": account_id,
                    "userId": user_id,
                    "emailAddress": account_details["email"],
                    "name": account_details["name"],
                    "accessToken": access_token,
                    "provider": "AURINKO",
                },
            },
        )
        logger.info(f"Created/Updated New Account - {account}")
        return account
    except PrismaError:
        logger.error("Database error while creating/updating account", exc_info=True)
        raise PrismaError