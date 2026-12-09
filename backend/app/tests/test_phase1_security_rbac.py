import pytest
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from app.api.routes import admin, profile
from app.attendance_v2.routes import admin_attendance_routes, correction_log_routes


def _make_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.include_router(admin.router, prefix="/api/v1")
    test_app.include_router(profile.router, prefix="/api/v1")
    test_app.include_router(admin_attendance_routes.router)
    test_app.include_router(correction_log_routes.router)
    return test_app


@pytest.mark.asyncio
async def test_unauthenticated_requests_rejected():
    test_app = _make_test_app()
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for method, url in [
            ("GET", "/api/v1/profile/me/"),
            ("GET", "/api/v1/admin/users/"),
            ("PATCH", f"{admin_attendance_routes.router.prefix}/EMP001/2026-01-01/manual"),
            ("POST", f"{correction_log_routes.router.prefix}/apply"),
        ]:
            resp = await client.request(method, url)
            assert resp.status_code in (401, 403), f"{method} {url} returned {resp.status_code}"
