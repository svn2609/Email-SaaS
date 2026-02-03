from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime
import httpx
import logging

from app.db.prisma_client import prisma as db 
from app.utils.account import Account
from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/account", tags=["account"])

# ==================== Pydantic Models ====================

class EmailAddress(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    address: str

class AccountResponse(BaseModel):
    id: str
    emailAddress: str
    name: str

class EmailData(BaseModel):
    id: str
    from_: EmailAddress
    body: str
    bodySnippet: str
    emailLabel: Optional[str] = None
    subject: str
    sysLabels: List[str]
    sentAt: datetime

    class Config:
        fields = {'from_': 'from'}

class ThreadResponse(BaseModel):
    id: str
    emails: List[EmailData]
    # Add other thread fields as needed

class ReplyDetailsResponse(BaseModel):
    subject: str
    to: List[EmailAddress]
    cc: List[EmailAddress]
    from_: EmailAddress
    id: str

    class Config:
        fields = {'from_': 'from'}

class SendEmailRequest(BaseModel):
    accountId: str
    body: str
    subject: str
    from_: EmailAddress
    to: List[EmailAddress]
    cc: Optional[List[EmailAddress]] = None
    bcc: Optional[List[EmailAddress]] = None
    replyTo: EmailAddress
    inReplyTo: Optional[str] = None
    threadId: Optional[str] = None

    class Config:
        fields = {'from_': 'from'}

# ==================== Helper Functions ====================

async def trigger_email_sync(access_token: str):
    """Background task to sync emails"""
    try:
        account = Account(access_token)
        await account.sync_emails()
    except Exception as e:
        logger.error(f"Error syncing emails: {str(e)}")

async def search_orama(account_id: str, term: str):
    """Call the Orama Node.js service for search"""
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                f"{settings.ORAMA_SERVICE_URL}/vector-search",
                json={"accountId": account_id, "term": term},
                timeout=30.0
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Orama search error: {str(e)}")
            raise HTTPException(status_code=500, detail="Search service error")

# ==================== Routes ====================

# /accounts?user_id=...
@router.get("/accounts", response_model=List[AccountResponse])
async def get_accounts(user_id: str = Query(...)):
    """Get all accounts for a user"""
    accounts = await db.account.find_many(
        where={"userId": user_id},
        select={"id": True, "emailAddress": True, "name": True}
    )
    return accounts

# /num-threads?accountId=...&tab=...
@router.get("/num-threads")
async def get_num_threads(
    accountId: str = Query(...),
    tab: str = Query(...)
):
    """Get count of threads for an account filtered by tab"""
    logger.info("Inside Get No Of Threads !!!!")
    logger.info(f"Account ID :::: {accountId}")
    logger.info("\n\n\n")
    
    # Build filter
    filter_dict = {"accountId": accountId}
    
    if tab == "inbox":
        filter_dict["inboxStatus"] = True
    elif tab == "draft":
        filter_dict["draftStatus"] = True
    elif tab == "sent":
        filter_dict["sentStatus"] = True
    
    count = await db.thread.count(where=filter_dict)
    return {"count": count}

# /threads?accountId=...&tab=...&done=...
@router.get("/threads", response_model=List[ThreadResponse])
async def get_threads(
    accountId: str = Query(...),
    tab: str = Query(...),
    done: bool = Query(...),
    background_tasks: BackgroundTasks = None
):
    """Get threads for an account with optional background email sync"""
    
    # Get account to trigger sync
    account = await db.account.find_first(
        where={"id": accountId},
        select={"id": True, "accessToken": True}
    )
    
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Trigger background sync (fire and forget like in TS)
    logger.info("Triggering background email sync...")
    await trigger_email_sync(account["accessToken"])
    # if background_tasks:
    #     background_tasks.add_task(trigger_email_sync, account["accessToken"])
    
    # Build filter
    filter_dict = {"accountId": accountId, "done": done}
    
    if tab == "inbox":
        filter_dict["inboxStatus"] = True
    elif tab == "draft":
        filter_dict["draftStatus"] = True
    elif tab == "sent":
        filter_dict["sentStatus"] = True
    
    threads = await db.thread.find_many(
        where=filter_dict,
        include={
            "emails": {
                "orderBy": {"sentAt": "asc"},
                "select": {
                    "fromEmailAddress": True,
                    "body": True,
                    "bodySnippet": True,
                    "emailLabel": True,
                    "subject": True,
                    "sysLabels": True,
                    "id": True,
                    "sentAt": True
                }
            }
        },
        take=15,
        order_by={"lastMessageDate": "desc"}
    )
    
    return threads

# /suggestions?accountId=...
@router.get("/suggestions")
async def get_suggestions(accountId: str = Query(...)):
    """Get email address suggestions for an account"""
    suggestions = await db.emailAddress.find_many(
        where={"accountId": accountId},
        select={"address": True, "name": True}
    )
    return suggestions

# /reply-details?accountId=...&threadId=...
@router.get("/reply-details", response_model=ReplyDetailsResponse)
async def get_reply_details(
    accountId: str = Query(...),
    threadId: str = Query(...)
):
    """Get reply details for composing a reply to a thread"""
    
    # Get account info
    account = await db.account.find_first(
        where={"id": accountId},
        select={"id": True, "name": True, "emailAddress": True}
    )
    
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Get thread with emails
    thread = await db.thread.find_first(
        where={"id": threadId},
        include={
            "emails": {
                "orderBy": {"sentAt": "asc"},
                "select": {
                    "fromEmailAddress": True,
                    "to": True,
                    "cc": True,
                    "bcc": True,
                    "sentAt": True,
                    "subject": True,
                    "internetMessageId": True
                }
            }
        }
    )
    
    if not thread or len(thread.get("emails", [])) == 0:
        raise HTTPException(status_code=404, detail="Thread not found or empty")
    
    # Find last external email (reverse and find first that's not from this account)
    emails = thread["emails"]
    last_external_email = None
    
    for email in reversed(emails):
        if email["from"]["id"] != accountId:
            last_external_email = email
            break
    
    if not last_external_email:
        raise HTTPException(status_code=404, detail="No external email found in thread")
    
    # Build reply details
    return {
        "subject": last_external_email["subject"],
        "to": [
            last_external_email["from"],
            *[addr for addr in last_external_email["to"] if addr["id"] != accountId]
        ],
        "cc": [addr for addr in last_external_email["cc"] if addr["id"] != accountId],
        "from": {
            "name": account["name"],
            "address": account["emailAddress"]
        },
        "id": last_external_email["internetMessageId"]
    }

# /send-email
# accountId
# body
# subject
# from_
# to
# cc
# bcc
# replyTo
# inReplyTo
# threadId
@router.post("/send-email")
async def send_email(request: SendEmailRequest):
    """Send an email via the account"""
    
    # Get account with access token
    account = await db.account.find_first(
        where={"id": request.accountId},
        select={"id": True, "accessToken": True}
    )
    
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Initialize Account and send email
    acc = Account(account["accessToken"])
    
    try:
        await acc.send_email(
            body=request.body,
            subject=request.subject,
            from_=request.from_.dict(),
            to=[addr.dict() for addr in request.to],
            cc=[addr.dict() for addr in request.cc] if request.cc else None,
            bcc=[addr.dict() for addr in request.bcc] if request.bcc else None,
            reply_to=request.replyTo.dict(),
            in_reply_to=request.inReplyTo,
            thread_id=request.threadId
        )
        return {"status": "success", "message": "Email sent successfully"}
    except Exception as e:
        logger.error(f"Error sending email: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to send email: {str(e)}")

# /search-emails?accountId=...&query=...
@router.post("/search-emails")
async def search_emails(
    accountId: str = Query(...),
    query: str = Query(...)  # Note: fixed typo from 'queery' to 'query'
):
    """Search emails using the Orama service"""
    try:
        results = await search_orama(accountId, query)
        return results
    except Exception as e:
        logger.error(f"Error searching emails: {str(e)}")
        raise HTTPException(status_code=500, detail="Email search failed")