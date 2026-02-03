import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from prisma.errors import PrismaError
from prisma import Json

from app.db.prisma_client import prisma
# NOTE: Orama integration - keeping code for future use
# from app.utils.orama import OramaClient
# from app.utils.embeddings import get_embeddings
from app.utils.markdown import turndown
from app.utils.embeddings import get_embeddings
from app.utils.orama_client import AsyncOramaClient
from app.core.config import settings

logger = logging.getLogger(__name__)

async def get_orama_client() -> AsyncOramaClient:
    # In real app, you might inject account_id from auth / Clerk user
    return AsyncOramaClient(base_url=settings.ORAMA_SERVICE_URL)

async def sync_emails_to_database(
    emails: List[Dict[str, Any]], 
    account_id: str,
    max_concurrent: int = 10
) -> None:
    """Python equivalent of syncEmailsToDatabase(emails, accountId)"""
    if not emails:
        logger.info("No emails to sync")
        return

    if not account_id:
        raise ValueError("account_id is required")

    logger.info("Syncing %d emails to database", len(emails))

    semaphore = asyncio.Semaphore(max_concurrent)

    async def process_email_with_limit(email: Dict[str, Any], index: int) -> None:
        async with semaphore:
            try:
                raw_body = email.get("body") or email.get("bodySnippet") or ""
                body_text = turndown(raw_body)
                embeddings = await get_embeddings(body_text)
                orama = await get_orama_client()

                logger.info("Inserting email %d into Orama (id=%s)", index + 1, email.get("id"))
                orama_doc = {
                    "subject": email.get("subject", ""),
                    "body": body_text,
                    "rawBody": email.get("bodySnippet") or "",
                    "fromEmailAddress": email.get("from", {}).get("address"),
                    "to": [t.get("address") for t in email.get("to", [])],
                    "sentAt": (
                        email.get("sentAt").isoformat()
                        if hasattr(email.get("sentAt"), "isoformat")
                        else str(email.get("sentAt"))
                    ),
                    "threadId": email.get("threadId"),
                    "embeddings": embeddings,
                }
                await orama.insert(
                    document=orama_doc,
                    account_id=account_id,
                )
                logger.info("Inserted email %d into Orama (id=%s)", index + 1, email.get("id"))
                await upsert_email(email, index, account_id)
            except Exception as exc:
                logger.error(
                    "Error processing email %d (id=%s): %s",
                    index + 1,
                    email.get("id"),
                    exc,
                    exc_info=True,
                )

    tasks = [
        process_email_with_limit(email, idx)
        for idx, email in enumerate(emails)
    ]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    error_count = sum(1 for r in results if isinstance(r, Exception))
    if error_count > 0:
        logger.warning(
            "Completed sync with %d errors out of %d emails",
            error_count,
            len(emails),
        )


async def upsert_email(
    email: Dict[str, Any],
    index: int,
    account_id: str,
) -> None:
    """Python equivalent of upsertEmail"""
    email_id = email.get("id")
    logger.info("Upserting email %d (id=%s)", index + 1, email_id)

    try:
        # -------- 0. Determine email label type --------
        sys_labels: List[str] = email.get("sysLabels", []) or []
        email_label_type: str = "inbox"

        logger.info("Inside SYnc to DB .... Sys Labels for email %s: %s", email_id, sys_labels)

        if "inbox" in sys_labels or "important" in sys_labels:
            email_label_type = "inbox"
        elif "sent" in sys_labels:
            email_label_type = "sent"
        elif "draft" in sys_labels:
            email_label_type = "draft"

        # -------- 1. Upsert EmailAddress records --------
        email_from = email.get("from") or {}
        to_list = email.get("to", []) or []
        cc_list = email.get("cc", []) or []
        bcc_list = email.get("bcc", []) or []
        reply_to_list = email.get("replyTo", []) or []

        all_addresses = [email_from, *to_list, *cc_list, *bcc_list, *reply_to_list]

        unique_by_address: Dict[str, Dict[str, Any]] = {}
        for addr in all_addresses:
            address_str = addr.get("address")
            if address_str:
                unique_by_address[address_str] = addr

        upsert_tasks = [
            upsert_email_address(addr, account_id)
            for addr in unique_by_address.values()
        ]
        upserted_addresses = await asyncio.gather(*upsert_tasks, return_exceptions=True)

        valid_addresses = [
            addr for addr in upserted_addresses 
            if addr and not isinstance(addr, Exception) and hasattr(addr, "address")
        ]

        address_map = {addr.address: addr for addr in valid_addresses}

        from_address = address_map.get(email_from.get("address"))
        if not from_address:
            logger.error("Failed to upsert `from` address for email %s", email_id)
            return

        to_addresses = [
            addr
            for item in to_list
            if (addr_str := item.get("address")) and (addr := address_map.get(addr_str))
        ]
        cc_addresses = [
            addr
            for item in cc_list
            if (addr_str := item.get("address")) and (addr := address_map.get(addr_str))
        ]
        bcc_addresses = [
            addr
            for item in bcc_list
            if (addr_str := item.get("address")) and (addr := address_map.get(addr_str))
        ]
        reply_to_addresses = [
            addr
            for item in reply_to_list
            if (addr_str := item.get("address")) and (addr := address_map.get(addr_str))
        ]

        participant_ids = list(
            {
                from_address.id,
                *[a.id for a in to_addresses],
                *[a.id for a in cc_addresses],
                *[a.id for a in bcc_addresses],
            }
        )

        # -------- 2. Upsert Thread --------
        thread_id = email.get("threadId")
        if not thread_id:
            logger.error("Missing threadId for email %s", email_id)
            return

        sent_at = _to_datetime(email.get("sentAt"))

        thread = await prisma.thread.upsert(
            where={"id": thread_id},
            data={
                "update": {
                    "subject": email.get("subject"),
                    "accountId": account_id,
                    "lastMessageDate": sent_at,
                    "participantIds": participant_ids,
                },
                "create": {
                    "id": thread_id,
                    "accountId": account_id,
                    "subject": email.get("subject"),
                    "done": False,
                    "draftStatus": email_label_type == "draft",
                    "inboxStatus": email_label_type == "inbox",
                    "sentStatus": email_label_type == "sent",
                    "lastMessageDate": sent_at,
                    "participantIds": participant_ids,
                },
            },
        )

        # -------- 3. Prepare safe values for all fields --------
        created_time = _to_datetime(email.get("createdTime"))
        received_at = _to_datetime(email.get("receivedAt"))
        now = _now_utc()

        # CRITICAL: Convert internetHeaders to proper Json type
        # Schema expects Json[] which is a list of JSON-compatible dicts
        internet_headers_raw = email.get("internetHeaders", [])
        if not isinstance(internet_headers_raw, list):
            internet_headers_raw = []
        
        # Convert each header to Json type if it's a dict
        internet_headers_safe = []
        for header in internet_headers_raw:
            if isinstance(header, dict):
                # Wrap in Json() to make Prisma happy
                internet_headers_safe.append(Json(header))
        
        # Handle nativeProperties as Json type
        native_props = email.get("nativeProperties")
        if isinstance(native_props, dict):
            native_properties_safe = Json(native_props)
        else:
            native_properties_safe = Json({})

        # Safe array fields
        sys_labels_safe = email.get("sysLabels", []) or []
        keywords_safe = email.get("keywords", []) or []
        sys_classifications_safe = email.get("sysClassifications", []) or []
        omitted_safe = email.get("omitted", []) or []

        # Safe primitive fields
        sensitivity_safe = email.get("sensitivity") or "normal"
        has_attachments_safe = bool(email.get("hasAttachments"))

        # -------- 4. Upsert Email --------
        await prisma.email.upsert(
            where={"id": email_id},
            data={
                "update": {
                    "threadId": thread.id,
                    "createdTime": created_time,
                    "lastModifiedTime": now,
                    "sentAt": sent_at,
                    "receivedAt": received_at,
                    "internetMessageId": email.get("internetMessageId"),
                    "subject": email.get("subject"),
                    "sysLabels": sys_labels_safe,
                    "keywords": keywords_safe,
                    "sysClassifications": sys_classifications_safe,
                    "sensitivity": sensitivity_safe,
                    "meetingMessageMethod": email.get("meetingMessageMethod"),
                    "fromId": from_address.id,
                    "to": {"set": [{"id": a.id} for a in to_addresses]},
                    "cc": {"set": [{"id": a.id} for a in cc_addresses]},
                    "bcc": {"set": [{"id": a.id} for a in bcc_addresses]},
                    "replyTo": {"set": [{"id": a.id} for a in reply_to_addresses]},
                    "hasAttachments": has_attachments_safe,
                    "internetHeaders": internet_headers_safe,
                    "body": email.get("body"),
                    "bodySnippet": email.get("bodySnippet"),
                    "inReplyTo": email.get("inReplyTo"),
                    "references": email.get("references"),
                    "threadIndex": email.get("threadIndex"),
                    "nativeProperties": native_properties_safe,
                    "folderId": email.get("folderId"),
                    "omitted": omitted_safe,
                    "emailLabel": email_label_type,
                },
                "create": {
                    "id": email_id,
                    "emailLabel": email_label_type,
                    # CRITICAL: Use threadId for foreign key, NOT thread relation
                    "threadId": thread.id,
                    "createdTime": created_time,
                    "lastModifiedTime": now,
                    "sentAt": sent_at,
                    "receivedAt": received_at,
                    "internetMessageId": email.get("internetMessageId"),
                    "subject": email.get("subject"),
                    "sysLabels": sys_labels_safe,
                    "internetHeaders": internet_headers_safe,
                    "keywords": keywords_safe,
                    "sysClassifications": sys_classifications_safe,
                    "sensitivity": sensitivity_safe,
                    "meetingMessageMethod": email.get("meetingMessageMethod"),
                    # CRITICAL: Use fromId for foreign key, NOT fromEmailAddress relation
                    "fromId": from_address.id,
                    "to": {"connect": [{"id": a.id} for a in to_addresses]},
                    "cc": {"connect": [{"id": a.id} for a in cc_addresses]},
                    "bcc": {"connect": [{"id": a.id} for a in bcc_addresses]},
                    "replyTo": {"connect": [{"id": a.id} for a in reply_to_addresses]},
                    "hasAttachments": has_attachments_safe,
                    "body": email.get("body"),
                    "bodySnippet": email.get("bodySnippet"),
                    "inReplyTo": email.get("inReplyTo"),
                    "references": email.get("references"),
                    "threadIndex": email.get("threadIndex"),
                    "nativeProperties": native_properties_safe,
                    "folderId": email.get("folderId"),
                    "omitted": omitted_safe,
                },
            },
        )

        # -------- 5. Update thread statuses --------
        thread_emails = await prisma.email.find_many(
            where={"threadId": thread.id},
            order={"receivedAt": "asc"},
        )

        thread_folder_type = "sent"
        for te in thread_emails:
            if te.emailLabel == "inbox":
                thread_folder_type = "inbox"
                break
            elif te.emailLabel == "draft":
                thread_folder_type = "draft"

        await prisma.thread.update(
            where={"id": thread.id},
            data={
                "draftStatus": thread_folder_type == "draft",
                "inboxStatus": thread_folder_type == "inbox",
                "sentStatus": thread_folder_type == "sent",
            },
        )

        # -------- 6. Upsert attachments --------
        attachments = email.get("attachments", []) or []
        if attachments:
            attachment_tasks = [
                upsert_attachment(email_id, attachment)
                for attachment in attachments
            ]
            await asyncio.gather(*attachment_tasks, return_exceptions=True)

    except PrismaError as e:
        logger.error("Prisma error for email %s: %s", email_id, e, exc_info=True)
        raise
    except Exception as e:
        logger.error("Unknown error for email %s: %s", email_id, e, exc_info=True)
        raise


async def upsert_email_address(
    address: Dict[str, Any],
    account_id: str,
) -> Optional[Any]:
    """Python equivalent of upsertEmailAddress"""
    try:
        addr_str = address.get("address") or ""
        if not addr_str:
            logger.warning("Skipping email address with empty address field")
            return None

        name = address.get("name")
        raw = address.get("raw")

        return await prisma.emailaddress.upsert(
            where={
                "accountId_address": {
                    "accountId": account_id,
                    "address": addr_str,
                }
            },
            data={
                "update": {
                    "name": name,
                    "raw": raw,
                },
                "create": {
                    "address": addr_str,
                    "name": name,
                    "raw": raw,
                    "accountId": account_id,
                },
            },
        )
    except PrismaError as e:
        logger.error("Failed to upsert email address %s: %s", address.get("address"), e, exc_info=True)
        return None
    except Exception as e:
        logger.error("Unexpected error upserting email address %s: %s", address.get("address"), e, exc_info=True)
        return None


async def upsert_attachment(email_id: str, attachment: Dict[str, Any]) -> None:
    """Python equivalent of upsertAttachment"""
    try:
        attachment_id = attachment.get("id") or ""
        if not attachment_id:
            logger.warning("Skipping attachment with no ID for email %s", email_id)
            return

        await prisma.emailattachment.upsert(
            where={"id": attachment_id},
            data={
                "update": {
                    "name": attachment.get("name"),
                    "mimeType": attachment.get("mimeType"),
                    "size": attachment.get("size"),
                    "inline": attachment.get("inline"),
                    "contentId": attachment.get("contentId"),
                    "content": attachment.get("content"),
                    "contentLocation": attachment.get("contentLocation"),
                },
                "create": {
                    "id": attachment.get("id"),
                    "emailId": email_id,
                    "name": attachment.get("name"),
                    "mimeType": attachment.get("mimeType"),
                    "size": attachment.get("size"),
                    "inline": attachment.get("inline"),
                    "contentId": attachment.get("contentId"),
                    "content": attachment.get("content"),
                    "contentLocation": attachment.get("contentLocation"),
                },
            },
        )
    except PrismaError as e:
        logger.error("Failed to upsert attachment for email %s: %s", email_id, e, exc_info=True)
    except Exception as e:
        logger.error("Unexpected error upserting attachment for email %s: %s", email_id, e, exc_info=True)


def _to_datetime(value: Any) -> Optional[datetime]:
    """Convert various datetime representations to datetime object"""
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        logger.warning("Failed to parse datetime value: %s", value)
        return None


def _now_utc() -> datetime:
    """Get current UTC datetime"""
    return datetime.now(timezone.utc)






# """
# from app.clients.orama_client import OramaClient
# from app.utils.markdown import turndown
# from app.utils.embeddings import get_embeddings  # If you have Python embeddings

# async def sync_emails_to_database(
#     emails: List[Dict[str, Any]], 
#     account_id: str,
#     max_concurrent: int = 10,
#     use_orama: bool = True  # Feature flag
# ) -> None:
#     """Sync emails to database and optionally to Orama"""
    
#     if not emails:
#         logger.info("No emails to sync")
#         return

#     logger.info("Syncing %d emails to database", len(emails))

#     # Initialize Orama client if enabled
#     orama_client = None
#     if use_orama:
#         orama_client = OramaClient(account_id)
#         await orama_client.initialize()

#     semaphore = asyncio.Semaphore(max_concurrent)

#     async def process_email_with_limit(email: Dict[str, Any], index: int) -> None:
#         async with semaphore:
#             try:
#                 # Convert HTML to markdown
#                 raw_body = email.get("body") or email.get("bodySnippet") or ""
#                 body_text = turndown(raw_body)

#                 # Insert into Orama if enabled
#                 if orama_client:
#                     try:
#                         # Get embeddings (you can call Orama service for this too)
#                         # Or use local Python embeddings library
#                         embeddings = await get_embeddings(body_text)
                        
#                         await orama_client.insert({
#                             "subject": email.get("subject", ""),
#                             "body": body_text,
#                             "rawBody": email.get("bodySnippet", ""),
#                             "from": email["from"]["address"],
#                             "to": [t["address"] for t in email.get("to", [])],
#                             "sentAt": email["sentAt"] if isinstance(email.get("sentAt"), str) 
#                                      else str(email.get("sentAt")),
#                             "threadId": email.get("threadId"),
#                             "embeddings": embeddings
#                         })
#                     except Exception as e:
#                         logger.warning(f"Failed to insert into Orama: {e}")
#                         # Continue even if Orama fails

#                 # Upsert into PostgreSQL
#                 await upsert_email(email, index, account_id)

#             except Exception as exc:
#                 logger.error(
#                     "Error processing email %d (id=%s): %s",
#                     index + 1,
#                     email.get("id"),
#                     exc,
#                     exc_info=True,
#                 )

#     tasks = [
#         process_email_with_limit(email, idx)
#         for idx, email in enumerate(emails)
#     ]

#     results = await asyncio.gather(*tasks, return_exceptions=True)

#     # Close Orama client
#     if orama_client:
#         await orama_client.close()

#     error_count = sum(1 for r in results if isinstance(r, Exception))
#     if error_count > 0:
#         logger.warning(
#             "Completed sync with %d errors out of %d emails",
#             error_count,
#             len(emails),
#         )
# """