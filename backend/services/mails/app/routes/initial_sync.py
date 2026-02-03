# app/routes/users.py
import httpx
import logging
from typing import Any, Dict, Optional, List
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi import APIRouter, Depends, HTTPException, status, Body, Request, BackgroundTasks

from app.core.config import settings
from app.db.prisma_client import prisma

from app.db.accounts import getAccount, updateAccount
from app.utils.account import Account
from app.utils.sync_to_db import sync_emails_to_database

import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/mails", tags=["mails"])

# ---------- Routes ----------

@router.post(
    "/initial_sync",
    status_code=status.HTTP_201_CREATED,
    summary="Syncing Emails for the first time",
)
async def intial_mail_sync(
    data: Dict[str, Any] = Body(...),
):
    logger.info("Received Request !!!Inside Initial Mail Sync Function !!!")
    # logger.info(f"Request Data ::::  - {data['accountId']}")
    logger.info(f"Request Data ::::  - {data['accountId']}")
    logger.info(f"Request Data ::::  - {data['userId']}")

    required_fields = ["accountId", "userId"]
    missing = [f for f in required_fields if f not in data]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing fields: {', '.join(missing)}",
        )
    
    try:
        dbaccount = await getAccount(data["accountId"], data["userId"])
        if not dbaccount:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Account not found",
            )
    except Exception as e:
        # e.g. unique constraint on emailAddress
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Failed to fetch account: {str(e)}",
        )

    logger.info("Performing Initial Sync")
    logger.info(f"Account Details ::: {dbaccount}")
    account = Account(token=dbaccount.accessToken)
    
    response = await account.perform_initial_sync()
    if not response:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to perform initial sync",
        )
    emails = response.get("emails", [])
    delta_token = response.get("deltaToken")
    

    logger.info(f"Initial Sync Completed. Emails Fetched: {len(emails)}, Delta Token: {delta_token}")
    logger.info("Syncing Emails to Database")

    try:
        await updateAccount(data["accountId"], delta_token)
    except Exception as e:
        logger.error("Error updating account delta token", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update account delta token: {str(e)}",
        )
    
    # Sync emails to database
    try:
        await sync_emails_to_database(emails, data["accountId"])
    except Exception as e:
        logger.error("Error syncing emails to database", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to sync emails to database: {str(e)}",
        )
    logger.info(f"{len(emails)} Emails synced to database successfully")

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"success": True, "emails_synced": len(emails)},
    )