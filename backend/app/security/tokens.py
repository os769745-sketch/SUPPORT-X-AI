from datetime import UTC, datetime, timedelta
import secrets

import jwt

from backend.app.core.config import get_access_token_minutes, get_jwt_secret_key

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "support-x-api"


def create_access_token(user_id: int) -> tuple[str, str, datetime, int]:
    expires_in = get_access_token_minutes() * 60
    now = datetime.now(UTC)
    expires_at = now + timedelta(seconds=expires_in)
    token_id = secrets.token_urlsafe(32)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "jti": token_id,
            "iat": now,
            "exp": expires_at,
            "iss": JWT_ISSUER,
        },
        get_jwt_secret_key(),
        algorithm=JWT_ALGORITHM,
    )
    return token, token_id, expires_at, expires_in


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        get_jwt_secret_key(),
        algorithms=[JWT_ALGORITHM],
        issuer=JWT_ISSUER,
        options={"require": ["exp", "iat", "iss", "jti", "sub"]},
    )
