import sys
sys.path.insert(0, "backend")
from app.main import app
from fastapi.routing import APIRoute

routes = [r for r in app.routes if isinstance(r, APIRoute)]
unauth = []
auth_only = []
perm_protected = []

for r in routes:
    all_deps = []
    stack = list(r.dependant.dependencies or [])
    while stack:
        d = stack.pop()
        all_deps.append(getattr(d.call, "__name__", str(d.call)))
        stack.extend(d.dependencies or [])
    has_perm = any("_perm_guard" in x for x in all_deps)
    has_auth = any("get_current_user" in x for x in all_deps)
    methods = ",".join(sorted(r.methods - {"HEAD", "OPTIONS"}))
    if has_perm:
        perm_protected.append((methods, r.path))
    elif has_auth:
        auth_only.append((methods, r.path))
    else:
        unauth.append((methods, r.path))

print(f"Total APIRoutes: {len(routes)}")
print(f"Permission-protected: {len(perm_protected)}")
print(f"Auth-only (no require_permission): {len(auth_only)}")
print(f"Unauthenticated: {len(unauth)}")
print("\n--- Sample Unauthenticated (first 25) ---")
for m, p in unauth[:25]:
    print(f"  {m:10s} {p}")
print("\n--- Sample Auth-Only (first 25) ---")
for m, p in auth_only[:25]:
    print(f"  {m:10s} {p}")
