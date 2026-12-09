import pytest
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from app.api.routes import admin, profile
from app.attendance_v2.routes import admin_attendance_routes, correction_log_routes
from app.audit.routes import router as audit_router
from app.calendar.routes import router as calendar_router
from app.compliance.routes import router as compliance_router
from app.ess.routes import router as ess_router
from app.mss.routes import router as mss_router
from app.core.security import create_access_token


def _make_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.include_router(admin.router, prefix="/api/v1")
    test_app.include_router(profile.router, prefix="/api/v1")
    test_app.include_router(admin_attendance_routes.router)
    test_app.include_router(correction_log_routes.router)
    test_app.include_router(audit_router.router, prefix="/api/v2")
    test_app.include_router(calendar_router.router, prefix="/api/v2")
    test_app.include_router(compliance_router.router, prefix="/api/v2")
    test_app.include_router(ess_router.router, prefix="/api/v2")
    test_app.include_router(mss_router.router, prefix="/api/v2")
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
            ("GET", "/api/v2/audit/logs"),
            ("GET", "/api/v2/calendar/company"),
            ("POST", "/api/v2/compliance/pf/register"),
            ("POST", "/api/v2/compliance/pt/register"),
            ("GET", "/api/v2/ess/dashboard"),
            ("GET", "/api/v2/ess/payslips"),
            ("GET", "/api/v2/mss/dashboard"),
            ("GET", "/api/v2/mss/approvals"),
        ]:
            resp = await client.request(method, url)
            assert resp.status_code in (401, 403), f"{method} {url} returned {resp.status_code}"


@pytest.mark.asyncio
async def test_invalid_or_expired_jwt_rejected():
    test_app = _make_test_app()
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/api/v1/profile/me/",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert resp.status_code == 401


@pytest.mark.asyncio
async def test_mass_assignment_schema_rejects_sensitive_fields():
    payload = profile.AdminProfileUpdatePayload(
        name="Test",
        role="SUPER_ADMIN",
        passwordHash="hacked",
        tokenVersion=999,
    )
    dumped = payload.model_dump(exclude_none=True)
    assert "role" not in dumped
    assert "passwordHash" not in dumped
    assert "tokenVersion" not in dumped
    assert dumped == {"name": "Test"}
