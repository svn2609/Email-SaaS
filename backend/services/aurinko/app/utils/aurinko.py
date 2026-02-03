import httpx
import logging
from typing import Literal
from urllib.parse import urlencode
from typing import Optional, Dict, Any

from app.core.config import settings

logger = logging.getLogger(__name__)
# logger.info("Setting. :::::::; ", settings)
# logger.info("Setting. :::::::; ", settings.model_config())

async def get_aurinko_auth_url(
    service_type: Literal["Google", "Office365"],
    current_user: dict,
) -> str:
    """
    Equivalent of getAurionkoAuthUrl in Next.js
    """
    user_id = current_user.get("id") or current_user.get("userId")

    if not user_id:
        raise Exception("Unauthorized !!")

    params = {
        "clientId": settings.AURINKO_CLIENT_ID,
        "serviceType": service_type,
        "scopes": "Mail.Read Mail.ReadWrite Mail.Send Mail.Drafts Mail.All",
        "responseType": "code",
        "returnUrl": f"{settings.NEXT_PUBLIC_URL}/api/aurinko/callback",
    }

    return f"https://api.aurinko.io/v1/auth/authorize?{urlencode(params)}"

async def exchange_code_for_access_token(code: str) -> Optional[Dict[str, Any]]:
    """
    Equivalent of exchangeCodeForAcessToken(code)
    """
    logger.info("\n\n\n\n")
    logger.info("Exchanging code for access token...",  code)
    url = f"https://api.aurinko.io/v1/auth/token/{code}"

    logger.info("URL :::::::::: ", url)
    logger.info("\n\n\n\n")

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                auth=(settings.AURINKO_CLIENT_ID, settings.AURINKO_CLIENT_SECRET),
                headers={
                    "Content-Type": "application/json"
                }
            )
            response.raise_for_status()
            logger.info("Exchanged code for access token successfully.", response.json())
            return response.json()  # returns {accountId, accessToken, userId, userSession}

    except httpx.HTTPStatusError as e:
        logger.error("Aurinko token exchange failed: %s", e.response.text)
        return None
    except Exception as e:
        logger.error("Unexpected error exchanging Aurinko token: %s", str(e))
        return None

async def get_account_details(access_token: str) -> Dict[str, Any]:
    """
    Equivalent of getAccountDetails(accessToken)
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.aurinko.io/v1/account",
                headers={
                    "Authorization": f"Bearer {access_token}"
                }
            )
            response.raise_for_status()
            return response.json()  # { email, name }

    except httpx.HTTPStatusError as e:
        logger.error("Error fetching Aurinko account details: %s", e.response.text)
        raise
    except Exception as e:
        logger.error("Unexpected error fetching account details: %s", str(e))
        raise

def trigger_initial_sync(account_id: str, user_id: str):
    """
    This is a BACKGROUND TASK (sync function).
    It just sends a request to your email-sync microservice.
    """
    try:
        logger.info("Triggering initial sync...")
        url = f"{settings.INITIAL_EMAIL_SYNC_SERVICE_URL}"
        logger.info(url)
        payload = {
            "accountId": account_id,
            "userId": user_id,
        }

        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()

        logger.info(f"Triggered initial sync for account {account_id}")

    except Exception as e:
        logger.error(f"Failed to trigger initial sync: {e}", exc_info=True)
