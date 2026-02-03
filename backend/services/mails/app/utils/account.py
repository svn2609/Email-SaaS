import asyncio
import logging
from typing import Any, Dict, List, Optional

import httpx

from app.db.accounts import getAccountByToken, updateAccount

from app.utils.sync_to_db import sync_emails_to_database

logger = logging.getLogger(__name__)


class Account:
    def __init__(self, token: str):
        self.token = token
        self.base_url = "https://api.aurinko.io/v1"

    # ---- internal helpers ----

    async def _start_sync(self) -> Dict[str, Any]:
        """
        POST https://api.aurinko.io/v1/email/sync
        """
        url = f"{self.base_url}/email/sync"

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                url,
                json={},
                headers={"Authorization": f"Bearer {self.token}"},
                params={"daysWithin": 1, "bodyType": "html"},
                timeout=60.0,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_updated_emails(
        self,
        *,
        delta_token: Optional[str] = None,
        page_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        GET https://api.aurinko.io/v1/email/sync/updated
        """
        url = f"{self.base_url}/email/sync/updated"
        params: Dict[str, str] = {}
        if delta_token:
            params["deltaToken"] = delta_token
        if page_token:
            params["pageToken"] = page_token

        logger.info("Inside get_updated_emails, params=%s", params)
        logger.info("Access Token: %s", self.token)

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                url,
                headers={"Authorization": f"Bearer {self.token}"},
                params=params,
                timeout=60.0,
            )
            resp.raise_for_status()
            return resp.json()

    # ---- main flows ----

    async def perform_initial_sync(self) -> Optional[Dict[str, Any]]:
        try:
            logger.info("Inside Initial Sync")
            sync_response = await self._start_sync()
            logger.info("Sync started...")

            # Wait until ready
            while not sync_response.get("ready", False):
                await asyncio.sleep(1.0)
                sync_response = await self._start_sync()

            logger.info("Sync completed!")

            stored_delta_token: str = sync_response["syncUpdatedToken"]
            logger.info("Got delta token: %s", stored_delta_token)
            logger.info("Calling get_updated_emails for initial batch")

            updated_response = await self.get_updated_emails(delta_token=stored_delta_token)
            logger.info("Got initial emails from updated endpoint")

            # If nextDeltaToken present, update stored token
            if updated_response.get("nextDeltaToken"):
                stored_delta_token = updated_response["nextDeltaToken"]

            all_emails: List[Dict[str, Any]] = updated_response.get("records", [])

            logger.info("Initial batch size: %d emails", len(all_emails))

            # Fetch all pages if more exist
            while updated_response.get("nextPageToken"):
                next_page = updated_response["nextPageToken"]
                updated_response = await self.get_updated_emails(page_token=next_page)
                all_emails.extend(updated_response.get("records", []))

                if updated_response.get("nextDeltaToken"):
                    stored_delta_token = updated_response["nextDeltaToken"]

            logger.info(
                "Initial sync completed; total emails synced: %d",
                len(all_emails),
            )

            return {
                "emails": all_emails,
                "deltaToken": stored_delta_token,
            }

        except httpx.HTTPError as e:
            logger.error("HTTP error during initial sync: %s", str(e), exc_info=True)
        except Exception as e:
            logger.error("Error during initial sync: %s", str(e), exc_info=True)

        return None

    async def send_email(
        self,
        *,
        from_: Dict[str, Any],
        subject: str,
        body: str,
        to: List[Dict[str, Any]],
        in_reply_to: Optional[str] = None,
        thread_id: Optional[str] = None,
        references: Optional[str] = None,
        cc: Optional[List[Dict[str, Any]]] = None,
        bcc: Optional[List[Dict[str, Any]]] = None,
        reply_to: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Mirrors sendEmail() from TS.
        EmailAddress is represented as Dict[str, Any] (e.g. {"email": "...", "name": "..."})
        """
        url = f"{self.base_url}/email/messages"

        payload: Dict[str, Any] = {
            "from": from_,
            "subject": subject,
            "body": body,
            "to": to,
            "inReplyTo": in_reply_to,
            "references": references,
            "threadId": thread_id,
            "cc": cc,
            "bcc": bcc,
            "replyTo": [reply_to] if reply_to is not None else None,
        }

        # Remove None values so we don't send them in JSON
        payload = {k: v for k, v in payload.items() if v is not None}

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    url,
                    json=payload,
                    params={"returnIds": "true"},
                    headers={"Authorization": f"Bearer {self.token}"},
                    timeout=60.0,
                )
                resp.raise_for_status()
                data = resp.json()
                logger.info("Email sent ::: %s", data)
                return data
        except httpx.HTTPError as e:
            logger.error("HTTP error sending email: %s", str(e), exc_info=True)
            raise
        except Exception as e:
            logger.error("Unexpected error sending email: %s", str(e), exc_info=True)
            raise

    async def sync_emails(self) -> Dict[str, Any]:
        
        account = await getAccountByToken(self.token)
        if not account:
            raise RuntimeError("Account not found !!")

        if not account.nextDeltaToken:
            raise RuntimeError("Account not ready for sync")

        response = await self.get_updated_emails(
            delta_token=account.nextDeltaToken
        )

        stored_delta_token: str = account.nextDeltaToken
        all_emails: List[Dict[str, Any]] = response.get("records", [])

        if response.get("nextDeltaToken"):
            stored_delta_token = response["nextDeltaToken"]

        # Fetch remaining pages
        while response.get("nextPageToken"):
            response = await self.get_updated_emails(
                page_token=response["nextPageToken"]
            )
            all_emails.extend(response.get("records", []))
            if response.get("nextDeltaToken"):
                stored_delta_token = response["nextDeltaToken"]

        # Sync emails into DB
        try:
            # If sync_emails_to_database is async, use: await sync_emails_to_database(...)
            sync_emails_to_database(all_emails, account.id)
        except Exception as e:
            logger.error("Error during sync to DB: %s", str(e), exc_info=True)

        # Update latest delta token
        await updateAccount(account.id, stored_delta_token)

        return {
            "emails": all_emails,
            "deltaToken": stored_delta_token,
        }
