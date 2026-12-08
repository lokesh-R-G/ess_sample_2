"""
API Lifecycle Runner: Executes FastAPI read/write endpoints against the isolated DB
to verify Stage 4 (Backend reception) and Stage 8 (API response).
"""
from __future__ import annotations

from typing import Any, Optional
from httpx import ASGITransport, AsyncClient
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.main import app


async def call_api_with_isolated_db(
    method: str,
    path: str,
    isolated_db: AsyncIOMotorDatabase,
    json_body: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
) -> tuple[int, Any]:
    """
    Invoke a FastAPI route in-process using ASGITransport while overriding
    app.db.mongo.get_database to return the isolated test database.
    """
    import app.db.mongo as mongo_mod

    orig_get_db = mongo_mod.get_database
    mongo_mod.get_database = lambda: isolated_db  # type: ignore[assignment]
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.request(method=method, url=path, json=json_body, headers=headers)
            try:
                data = resp.json()
            except Exception:
                data = resp.text
            return resp.status_code, data
    finally:
        mongo_mod.get_database = orig_get_db  # type: ignore[assignment]
