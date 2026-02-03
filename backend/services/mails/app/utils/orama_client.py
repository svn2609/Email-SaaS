# async_orama_client.py
import os
from typing import Any, Dict, Optional

import httpx


class OramaServiceError(Exception):
    pass

# account_id

# search / verctor search
# account_id
# term

#insert
# document
# account_id

class AsyncOramaClient:
    
    def __init__(
        self,
        base_url: Optional[str] = None,
        account_id: Optional[str] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ):
        self.base_url = base_url or os.getenv("ORAMA_SERVICE_URL", "http://localhost:53477")
        self.account_id = account_id
        # Either use provided client (for dependency injection) or create one
        self._client = http_client or httpx.AsyncClient(timeout=30.0)

    async def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        resp = await self._client.post(url, json=payload)
        if resp.status_code >= 400:
            raise OramaServiceError(
                f"Orama service error {resp.status_code}: {resp.text}"
            )
        return resp.json()

    async def health(self) -> Dict[str, Any]:
        url = f"{self.base_url}/health"
        resp = await self._client.get(url)
        if resp.status_code >= 400:
            raise OramaServiceError(
                f"Orama health check failed {resp.status_code}: {resp.text}"
            )
        return resp.json()

    async def search(self, term: str, account_id: Optional[str] = None) -> Dict[str, Any]:
        acc_id = account_id or self.account_id
        if not acc_id:
            raise ValueError("account_id must be provided")
        payload = {"accountId": acc_id, "term": term}
        return await self._post("/search", payload)

    async def vector_search(self, term: str, account_id: Optional[str] = None) -> Dict[str, Any]:
        acc_id = account_id or self.account_id
        if not acc_id:
            raise ValueError("account_id must be provided")
        payload = {"accountId": acc_id, "term": term}
        return await self._post("/vector-search", payload)

    async def insert(
        self,
        document: Dict[str, Any],
        account_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        acc_id = account_id or self.account_id
        if not acc_id:
            raise ValueError("account_id must be provided")
        payload = {"accountId": acc_id, "document": document}
        return await self._post("/insert", payload)

    async def close(self):
        await self._client.aclose()
