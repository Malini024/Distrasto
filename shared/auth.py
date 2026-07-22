from datetime import datetime, timedelta
from functools import wraps
from typing import Optional

import jwt

SECRET_KEY = "change-me-in-production"   # noqa: S105
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

ROLES = {
    "ops_analyst": {"permissions": ["read:reconciliation", "read:exceptions", "write:exceptions"]},
    "ops_admin": {
        "permissions": [
            "read:reconciliation",
            "read:exceptions",
            "write:exceptions",
            "write:rules",
            "admin:system",
        ]
    },
}


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 401):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def create_access_token(username: str, role: str) -> str:
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": username, "role": role, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise AuthError("Token expired", 401)
    except jwt.InvalidTokenError:
        raise AuthError("Invalid token", 401)


def require_role(required_permission: str):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = kwargs.get("request")
            auth_header = request.headers.get("Authorization") if request else None
            if not auth_header:
                raise AuthError("Missing authorization header", 401)

            token = auth_header.replace("Bearer ", "")
            payload = verify_token(token)
            role = payload.get("role", "")
            role_perms = ROLES.get(role, {}).get("permissions", [])

            if required_permission not in role_perms:
                raise AuthError("Insufficient permissions", 403)

            kwargs["user"] = payload
            return await func(*args, **kwargs)

        return wrapper

    return decorator
