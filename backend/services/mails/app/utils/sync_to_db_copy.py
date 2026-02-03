import logging
from typing import Any, Dict, List, Optional

from prisma.errors import PrismaError

from app.db.prisma_client import prisma
# from app.utils.orama import OramaClient          # your Python Orama client
from app.utils.embeddings import get_embeddings  # your embeddings helper
# from app.utils.turndown import turndown          # html -> text converter
from app.utils.markdown import turndown

logger = logging.getLogger(__name__)


async def sync_emails_to_database(emails: List[Dict[str, Any]], account_id: str) -> None:
    """
    Python equivalent of syncEmailsToDatabase(emails, accountId)

    - Logs count
    - For each email:
      - Convert body HTML -> text
      - Get embeddings
      - Insert into Orama
      - Upsert into Postgres via Prisma
    """
    logger.info("Syncing %d emails to database", len(emails))

    # orama = OramaClient(account_id)
    # await orama.initialize()

    try:
        index = 0
        for email in emails:
            # Body: prefer full body, then snippet, else empty
            raw_body = email.get("body") or email.get("bodySnippet") or ""
            body_text = turndown(raw_body)

            # embeddings = await get_embeddings(body_text)

            # # Insert into Orama index
            # await orama.insert(
            #     {
            #         "subject": email.get("subject", ""),
            #         "body": body_text,
            #         "rawBody": email.get("bodySnippet", "") or "",
            #         "from": email["from"]["address"],
            #         "to": [t["address"] for t in email.get("to", [])],
            #         "sentAt": email["sentAt"].isoformat()
            #         if hasattr(email.get("sentAt"), "isoformat")
            #         else str(email.get("sentAt")),
            #         "threadId": email.get("threadId"),
            #         "embeddings": embeddings,
            #     }
            # )

            # Upsert into relational DB
            await upsert_email(email, index, account_id)
            index += 1

    except Exception as exc:
        logger.error("Error syncing emails to database: %s", exc, exc_info=True)


async def upsert_email(
    email: Dict[str, Any],
    index: int,
    account_id: str,
) -> None:
    """
    Python equivalent of upsertEmail(email, index, accountId)
    """
    logger.info("Upserting email %d (id=%s)", index + 1, email.get("id"))

    try:
        # -------- 0. Determine email label type --------
        sys_labels: List[str] = email.get("sysLabels", []) or []
        email_label_type: str = "inbox"  # default

        if "inbox" in sys_labels or "important" in sys_labels:
            email_label_type = "inbox"
        elif "sent" in sys_labels:
            email_label_type = "sent"
        elif "draft" in sys_labels:
            email_label_type = "draft"

        # -------- 1. Upsert EmailAddress records --------
        # TS version uses a Set of objects; in Python we'll deduplicate by address string.
        email_from = email.get("from") or {}
        to_list = email.get("to", []) or []
        cc_list = email.get("cc", []) or []
        bcc_list = email.get("bcc", []) or []
        reply_to_list = email.get("replyTo", []) or []

        all_addresses = [email_from, *to_list, *cc_list, *bcc_list, *reply_to_list]

        # Deduplicate by address
        unique_by_address: Dict[str, Dict[str, Any]] = {}
        for addr in all_addresses:
            address_str = addr.get("address") or ""
            if address_str:
                unique_by_address[address_str] = addr

        # Upsert each unique address
        upserted_addresses = []
        for addr in unique_by_address.values():
            upserted = await upsert_email_address(addr, account_id)
            if upserted:
                upserted_addresses.append(upserted)

        # Map: address string -> emailAddress record from DB
        address_map = {
            addr.address: addr for addr in upserted_addresses if getattr(addr, "address", None)
        }

        from_address = address_map.get(email_from.get("address"))
        if not from_address:
            logger.error("Failed to upsert `from` address for email %s", email.get("id"))
            return

        to_addresses = [
            address_map.get(a.get("address"))
            for a in to_list
            if address_map.get(a.get("address"))
        ]
        cc_addresses = [
            address_map.get(a.get("address"))
            for a in cc_list
            if address_map.get(a.get("address"))
        ]
        bcc_addresses = [
            address_map.get(a.get("address"))
            for a in bcc_list
            if address_map.get(a.get("address"))
        ]
        reply_to_addresses = [
            address_map.get(a.get("address"))
            for a in reply_to_list
            if address_map.get(a.get("address"))
        ]

        # Gather participant IDs (unique)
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

        # -------- 3. Upsert Email --------
        email_id = email.get("id")
        created_time = _to_datetime(email.get("createdTime"))
        received_at = _to_datetime(email.get("receivedAt"))
        now = _now_utc()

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
                    "sysLabels": email.get("sysLabels"),
                    "keywords": email.get("keywords"),
                    "sysClassifications": email.get("sysClassifications"),
                    "sensitivity": email.get("sensitivity"),
                    "meetingMessageMethod": email.get("meetingMessageMethod"),
                    "fromId": from_address.id,
                    "to": {"set": [{"id": a.id} for a in to_addresses]},
                    "cc": {"set": [{"id": a.id} for a in cc_addresses]},
                    "bcc": {"set": [{"id": a.id} for a in bcc_addresses]},
                    "replyTo": {"set": [{"id": a.id} for a in reply_to_addresses]},
                    "hasAttachments": email.get("hasAttachments"),
                    "internetHeaders": email.get("internetHeaders"),
                    "body": email.get("body"),
                    "bodySnippet": email.get("bodySnippet"),
                    "inReplyTo": email.get("inReplyTo"),
                    "references": email.get("references"),
                    "threadIndex": email.get("threadIndex"),
                    "nativeProperties": email.get("nativeProperties"),
                    "folderId": email.get("folderId"),
                    "omitted": email.get("omitted"),
                    "emailLabel": email_label_type,
                },
                "create": {
                    "id": email_id,
                    "emailLabel": email_label_type,
                    "threadId": thread.id,
                    "createdTime": created_time,
                    "lastModifiedTime": now,
                    "sentAt": sent_at,
                    "receivedAt": received_at,
                    "internetMessageId": email.get("internetMessageId"),
                    "subject": email.get("subject"),
                    "sysLabels": email.get("sysLabels"),
                    "internetHeaders": email.get("internetHeaders"),
                    "keywords": email.get("keywords"),
                    "sysClassifications": email.get("sysClassifications"),
                    "sensitivity": email.get("sensitivity"),
                    "meetingMessageMethod": email.get("meetingMessageMethod"),
                    "fromId": from_address.id,
                    "to": {"connect": [{"id": a.id} for a in to_addresses]},
                    "cc": {"connect": [{"id": a.id} for a in cc_addresses]},
                    "bcc": {"connect": [{"id": a.id} for a in bcc_addresses]},
                    "replyTo": {"connect": [{"id": a.id} for a in reply_to_addresses]},
                    "hasAttachments": email.get("hasAttachments"),
                    "body": email.get("body"),
                    "bodySnippet": email.get("bodySnippet"),
                    "inReplyTo": email.get("inReplyTo"),
                    "references": email.get("references"),
                    "threadIndex": email.get("threadIndex"),
                    "nativeProperties": email.get("nativeProperties"),
                    "folderId": email.get("folderId"),
                    "omitted": email.get("omitted"),
                },
            },
        )

        # -------- 3b. Update thread statuses based on all emails in thread --------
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

        # -------- 4. Upsert attachments --------
        for attachment in email.get("attachments", []) or []:
            await upsert_attachment(email_id, attachment)

    except PrismaError as e:
        logger.error("Prisma error for email %s: %s", email.get("id"), e, exc_info=True)
    except Exception as e:
        logger.error("Unknown error for email %s: %s", email.get("id"), e, exc_info=True)


async def upsert_email_address(
    address: Dict[str, Any],
    account_id: str,
):
    """
    Python equivalent of upsertEmailAddress(address, accountId)
    """
    try:
        addr_str = address.get("address") or ""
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
        logger.error("Failed to upsert email address %s: %s", address, e, exc_info=True)
        return None
    except Exception as e:
        logger.error("Unexpected error upserting email address %s: %s", address, e, exc_info=True)
        return None


async def upsert_attachment(email_id: str, attachment: Dict[str, Any]) -> None:
    """
    Python equivalent of upsertAttachment(emailId, attachment)
    """
    try:
        attachment_id = attachment.get("id") or ""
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


# ---- small datetime helpers ----
from datetime import datetime, timezone


def _to_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    try:
        # Aurinko may send ISO strings
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)
