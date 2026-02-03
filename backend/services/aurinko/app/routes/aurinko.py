# app/routes/users.py
import httpx
import logging
from typing import Any, Dict, Optional, List
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi import APIRouter, Depends, HTTPException, status, Body, Request, BackgroundTasks

from app.core.config import settings
from app.db.prisma_client import prisma
from app.db.accounts import updateAccunt
from app.utils.aurinko import get_account_details, exchange_code_for_access_token, get_aurinko_auth_url, trigger_initial_sync


import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/aurinko", tags=["users"])

# ---------- Routes ----------
@router.get(
    "/callback",
    status_code=status.HTTP_201_CREATED,
    summary="Handle Aurinko Callback",
)
async def link_account_callback(
    request: Request,
    background_tasks: BackgroundTasks,
):
    logger.info("Inside Link Account Callback Function")
    
    params = request.query_params

    status_param = params.get("status")
    if status_param != "success":
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"message": "Failed to Link Account"},
        )
    
    code = params.get("code")
    if not code:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"message": "No code provided"},
        )
    
    logger.info("Exchange Code")

    # Exchange Token Code 
    token = await exchange_code_for_access_token(code)
    if not token:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"message": "Failed to exchange code for access token"},
        )
    access_token: str = token["accessToken"]
    account_id: str = str(token["accountId"])


    logger.info("Getting Account Details Code")
    account_details = await get_account_details(access_token)
    if not account_details:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"message": "Failed to get Account Details for access token"},
        )

    user_id = params.get("user_id")
    logger.info("Updating Account Details Code")
    logger.info(f"Account Details: {account_details}")
    logger.info(f"Account Details: {access_token}")
    account = await updateAccunt(
        account_id = account_id, 
        data = {
            "access_token": access_token,
            "account_details": account_details
        },
        user_id = user_id
        )
    
    logger.info("INITIAL SYNC TRIGGERED !!!! !!!! !!!! !!!! !!!!")
    background_tasks.add_task(
        trigger_initial_sync,
        account_id=account_id,
        user_id=account.userId,
    )

    return {
        "success": True,
        "message": "Aurinko Account Linked Initialized!!!"
    }