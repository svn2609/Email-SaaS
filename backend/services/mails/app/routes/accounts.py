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

# Orama service URL (your Node.js server)
ORAMA_SERVICE_URL = settings.ORAMA_SERVICE_URL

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
    fromEmailAddress: EmailAddress
    body: str
    bodySnippet: str
    emailLabel: Optional[str] = None
    subject: str
    sysLabels: List[str]
    sentAt: datetime

    class Config:
        fields = {'fromEmailAddress': 'from'}

class ThreadResponse(BaseModel):
    id: str
    emails: List[EmailData]
    # Add other thread fields as needed

class ReplyDetailsResponse(BaseModel):
    subject: str
    to: List[EmailAddress]
    cc: List[EmailAddress]
    fromEmailAddress: EmailAddress
    id: str

    class Config:
        fields = {'fromEmailAddress': 'from'}

class SendEmailRequest(BaseModel):
    accountId: str
    body: str
    subject: str
    fromEmailAddress: EmailAddress
    to: List[EmailAddress]
    cc: Optional[List[EmailAddress]] = None
    bcc: Optional[List[EmailAddress]] = None
    replyTo: EmailAddress
    inReplyTo: Optional[str] = None
    threadId: Optional[str] = None

    class Config:
        fields = {'fromEmailAddress': 'from'}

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
                f"{ORAMA_SERVICE_URL}/vector-search",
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
@router.get("/accounts")
async def get_accounts(user_id: str = Query(...)):
    """Get all accounts for a user"""
    accounts = await db.account.find_many(
        where={"userId": user_id}
    )
    
    # Map to response format with only needed fields
    return [
        {
            "id": account.id,
            "emailAddress": account.emailAddress,
            "name": account.name
        }
        for account in accounts
    ]

# /getAccount?accountId=...&user_id=...
@router.get("/getAccount")
async def get_accounts(accountId: str = Query(...), user_id: str = Query(...)):
    """Get all accounts for a user"""
    account = await db.account.find_first(
        where={"id":accountId,"userId": user_id},
    )

    account = {
        "id": account.id, 
        "emailAddress": account.emailAddress, 
        "name": account.name, 
        "accessToken": account.accessToken
    }
    logger.info(f"Inside Get Account Details ::: ", account)
    # Map to response format with only needed fields
    return {"account":account}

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
@router.get("/threads")
async def get_threads(
    accountId: str = Query(...),
    tab: str = Query(...),
    done: bool = Query(...),
    background_tasks: BackgroundTasks = None
):
    """Get threads for an account with optional background email sync"""
    
    # Get account to trigger sync
    account = await db.account.find_first(
        where={"id": accountId}
    )
    
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Trigger background sync (fire and forget like in TS)
    # Trigger background sync (fire and forget like in TS)
    logger.info("Triggering background email sync...")
    await trigger_email_sync(account.accessToken)
    logger.info("Complete background email sync...")
    # if background_tasks:
    #     background_tasks.add_task(trigger_email_sync, account.accessToken)
    
    # Build filter
    filter_dict = {"accountId": accountId, "done": done}
    
    if tab == "inbox":
        filter_dict["inboxStatus"] = True
    elif tab == "draft":
        filter_dict["draftStatus"] = True
    elif tab == "sent":
        filter_dict["sentStatus"] = True

    logger.info("Fetching Threads... {filter_dict} ")



    #  ctx.db.thread.findMany({
    #         where: filter,
    #         include: {
    #             emails: {
    #                 orderBy: {
    #                     sentAt: "asc"
    #                 },
    #                 select: {
    #                     from: true,
    #                     body: true,
    #                     bodySnippet: true,
    #                     emailLabel: true,
    #                     subject: true,
    #                     sysLabels: true,
    #                     id: true,
    #                     sentAt: true
    #                 }
    #             }
    #         },
    #         take: 15,
    #         orderBy: {
    #             lastMessageDate: "desc"
    #         }
    #     })
    
    threads = await db.thread.find_many(
        where=filter_dict,
        include={
            "emails": {
                "orderBy": {"sentAt": "asc"},
                "include": {
                    "fromEmailAddress": True,
                },
            }
        },
        take=15,
        order={"lastMessageDate": "desc"},
    )
    
    logger.info(f"################Fetched {len(threads)} threads")
    if threads:
        first_thread = threads[0]
        if first_thread.emails:
            first_email = first_thread.emails[0]
            logger.info(
                "################ From Email Address Fetched !!!! %s <%s>",
                first_email.fromEmailAddress.name if first_email.fromEmailAddress else None,
                first_email.fromEmailAddress.address if first_email.fromEmailAddress else None,
            )
        else:
            logger.info("################ Thread has no emails yet")
    else:
        logger.info("################ No threads found")
    # Process threads to match response format

    result = []
    for thread in threads:
        thread_data = {
            "id": thread.id,
            "emails": [
                {
                    "id": email.id,
                    "from": email.fromEmailAddress,  # Prisma Python uses from_ for the field
                    "body": email.body,
                    "bodySnippet": email.bodySnippet,
                    "emailLabel": email.emailLabel,
                    "subject": email.subject,
                    "sysLabels": email.sysLabels,
                    "sentAt": email.sentAt
                }
                for email in thread.emails
            ]
        }
        result.append(thread_data)
    
    return {"threads":result}

# /threads?accountId=...&threadId=...
@router.get("/thread/id")
async def get_threads(
    accountId: str = Query(...),
    threadId: str = Query(...),
):
    """Get threads for an account with optional background email sync"""
    
    # Get account to trigger sync
    account = await db.account.find_first(
        where={"id": accountId},
        # include={
        #     "emails":{
        #         "orderBy": {"sentAt": "asc"},
        #         "include": {
        #             "fromEmailAddress": True,
        #         },
        #     }
        # }
    )
    
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    logger.info("Fetching Thread By ID... {threadId} ")
    logger.info("Fetching Thread By ID... {account.id} ")
    thread = await db.thread.find_first(
        where={"id": threadId, "accountId": accountId}
    )
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")    
    
    return {"thread":thread}


# /suggestions?accountId=...
@router.get("/suggestions")
async def get_suggestions(accountId: str = Query(...)):
    """Get email address suggestions for an account"""

    suggestions = await db.emailaddress.find_many(
            where={"accountId": accountId}
        )

    logger.info(f"################Fetched {len(suggestions)} suggestions")
    
    return {
        "suggestions":[
        {
            "address": s.address,
            "name": s.name
        }
        for s in suggestions
    ]
    }


# /reply-details?accountId=...&threadId=...
@router.get("/reply-details")
async def get_reply_details(
    accountId: str = Query(...),
    threadId: str = Query(...)
):
    """Get reply details for composing a reply to a thread"""
    
    # Get account info
    account = await db.account.find_first(
        where={"id": accountId}
    )
    
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Get thread with emails
    # const thread = await ctx.db.thread.findFirst({
    #         where: {
    #             id: input.threadId
    #         },
    #         include: {
    #             emails: {
    #                 orderBy: {sentAt:'asc'},
    #                 select: {
    #                     from: true,
    #                     to: true,
    #                     cc: true,
    #                     bcc: true,
    #                     sentAt: true,
    #                     subject: true,
    #                     internetMessageId: true,
    #                 }
    #             }
    #         }
    #     })
    
    # thread = await db.thread.find_first(
        # where={"id": threadId},
        # include={
            # "emails": True
        # }
    # )

    thread = await db.thread.find_first(
        where={"id": threadId},
        include={
            "emails":{
                "orderBy": {"sentAt": "asc"},
                "include": {
                    "fromEmailAddress": True,
                },
            }
                
        }
    )
    
    
    if not thread or len(thread.emails) == 0:
        raise HTTPException(status_code=404, detail="Thread not found or empty")
    
    # Sort emails by sentAt and find last external email
    sorted_emails = sorted(thread.emails, key=lambda e: e.sentAt)
    last_external_email = None
    
    for email in reversed(sorted_emails):
        # Check if email is from external sender (not the account owner)
        if email.fromId != accountId:
            last_external_email = email
            break
    
    if not last_external_email:
        raise HTTPException(status_code=404, detail="No external email found in thread")
    
    # Get the from email address
    from_email = await db.emailaddress.find_first(
        where={"id": last_external_email.fromId}
    )
    
    # Get to addresses (excluding the account's own address)
    to_addresses = []
    
    # Add the sender of the last external email
    if from_email:
        to_addresses.append({
            "id": from_email.id,
            "name": from_email.name,
            "address": from_email.address
        })
    
    # Get all "to" recipients from the last email (excluding current account)
    if hasattr(last_external_email, 'to') and last_external_email.to:
        for addr in last_external_email.to:
            if addr and addr.id != accountId:
                to_addresses.append({
                    "id": addr.id,
                    "name": addr.name,
                    "address": addr.address
                })
    
    # Get cc addresses (excluding the account's own address)
    cc_addresses = []
    if hasattr(last_external_email, 'cc') and last_external_email.cc:
        for addr in last_external_email.cc:
            if addr and addr.id != accountId:
                cc_addresses.append({
                    "id": addr.id,
                    "name": addr.name,
                    "address": addr.address
                })
    
    # Return with proper field names (not using response_model to avoid validation issues)
    return { "replyDetails": {
        "subject": last_external_email.subject,
        "to": to_addresses,
        "cc": cc_addresses,
        "from": {  # FastAPI will handle the serialization
            "name": account.name,
            "address": account.emailAddress
        },
        "id": last_external_email.internetMessageId
    }
    }

@router.post("/send-email")
async def send_email(request: SendEmailRequest):
    """Send an email via the account"""
    
    # Get account with access token
    account = await db.account.find_first(
        where={"id": request.accountId}
    )
    
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Initialize Account and send email
    acc = Account(account.accessToken)
    
    try:
        await acc.send_email(
            body=request.body,
            subject=request.subject,
            from_=request.fromEmailAddress.dict(),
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

@router.get("/search-emails")
async def search_emails(
    accountId: str = Query(...),
    query: str = Query(...)
):
    """Search emails using the Orama service"""
    try:
        results = await search_orama(accountId, query)
        return {"results":results}
    except Exception as e:
        logger.error(f"Error searching emails: {str(e)}")
        raise HTTPException(status_code=500, detail="Email search failed")