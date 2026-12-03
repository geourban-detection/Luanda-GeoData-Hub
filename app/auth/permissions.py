READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
USER_ROLES = frozenset({"admin", "operator", "viewer"})
BUSINESS_API_PREFIXES = (
    "/api/acquisitions",
    "/api/catalog",
    "/api/imagery",
    "/api/providers",
    "/api/tiles",
    "/api/v1/analysis",
    "/api/v1/catalog",
    "/api/v1/satellite",
)
READ_SIDE_EFFECT_PATHS = (
    "/api/catalog/search",
    "/api/acquisitions/search",
    "/api/v1/satellite/search",
)


def _under_prefix(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(f"{prefix}/")


def can_access(role: str, method: str, path: str) -> bool:
    if path in {"/api/v1/auth/me", "/api/v1/auth/logout"}:
        return True
    if role == "admin":
        return True
    if role == "operator":
        return any(_under_prefix(path, prefix) for prefix in BUSINESS_API_PREFIXES)
    if role != "viewer" or method not in READ_METHODS:
        return False
    if not any(_under_prefix(path, prefix) for prefix in BUSINESS_API_PREFIXES):
        return False
    return not any(_under_prefix(path, prefix) for prefix in READ_SIDE_EFFECT_PATHS)
