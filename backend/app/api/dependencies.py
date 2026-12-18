from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import ConfigurationError
from backend.app.db.session import get_db
from backend.app.models import RevokedAccessToken, User
from backend.app.security.tokens import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)
DatabaseSession = Annotated[Session, Depends(get_db)]


def get_token_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_access_token(credentials.credentials)
    except ConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except jwt.InvalidTokenError as error:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


TokenClaims = Annotated[dict, Depends(get_token_claims)]


def get_current_customer(
    claims: TokenClaims,
    session: DatabaseSession,
) -> User:
    token_id = claims.get("jti")
    subject = claims.get("sub")
    try:
        user_id = int(subject)
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=401,
            detail="Invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    if not isinstance(token_id, str) or not token_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if session.get(RevokedAccessToken, token_id) is not None:
        raise HTTPException(
            status_code=401,
            detail="Access token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    customer = session.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if customer is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or inactive account.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return customer


CurrentCustomer = Annotated[User, Depends(get_current_customer)]
