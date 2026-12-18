from datetime import UTC, datetime
import logging

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from backend.app.api.dependencies import CurrentCustomer, DatabaseSession, TokenClaims
from backend.app.core.config import ConfigurationError
from backend.app.models import CustomerProfile, RevokedAccessToken, User
from backend.app.schemas.auth import (
    AccessTokenResponse,
    CustomerLogin,
    CustomerProfileResponse,
    CustomerRegistration,
)
from backend.app.security.passwords import hash_password, verify_password
from backend.app.security.tokens import create_access_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["authentication"])
_DUMMY_PASSWORD_HASH = hash_password("support-x-unregistered-account-dummy-password")


def _profile_response(user: User) -> CustomerProfileResponse:
    if user.profile is None:
        raise HTTPException(status_code=404, detail="Customer profile not found.")
    return CustomerProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.profile.full_name,
        phone=user.profile.phone,
        created_at=user.profile.created_at,
    )


@router.post(
    "/auth/register",
    response_model=CustomerProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_customer(
    payload: CustomerRegistration,
    response: Response,
    session: DatabaseSession,
) -> CustomerProfileResponse:
    email = str(payload.email).casefold()
    existing_user = session.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(email=email, password_hash=hash_password(payload.password))
    user.profile = CustomerProfile(full_name=payload.full_name)
    session.add(user)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if session.scalar(select(User.id).where(User.email == email)) is not None:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists.",
            ) from error
        logger.error("Customer registration failed a database integrity constraint.")
        raise HTTPException(
            status_code=500,
            detail="The account could not be created.",
        ) from error
    session.refresh(user)
    session.refresh(user.profile)
    response.headers["Cache-Control"] = "no-store"
    return _profile_response(user)


@router.post("/auth/login", response_model=AccessTokenResponse)
def login_customer(payload: CustomerLogin, response: Response, session: DatabaseSession):
    email = str(payload.email).casefold()
    user = session.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    password_matches = verify_password(
        payload.password,
        user.password_hash if user is not None else _DUMMY_PASSWORD_HASH,
    )
    if user is None or not password_matches:
        raise HTTPException(
            status_code=401,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        token, _, _, expires_in = create_access_token(user.id)
    except ConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    response.headers["Cache-Control"] = "no-store"
    return AccessTokenResponse(access_token=token, expires_in=expires_in)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_customer(
    claims: TokenClaims,
    session: DatabaseSession,
) -> Response:
    token_id = claims.get("jti")
    subject = claims.get("sub")
    expires_at = claims.get("exp")
    try:
        user_id = int(subject)
        expires = datetime.fromtimestamp(expires_at, UTC)
    except (TypeError, ValueError, OSError) as error:
        raise HTTPException(status_code=401, detail="Invalid access token.") from error
    if not isinstance(token_id, str) or not token_id:
        raise HTTPException(status_code=401, detail="Invalid access token.")

    if session.get(RevokedAccessToken, token_id) is None:
        session.add(
            RevokedAccessToken(
                jti=token_id,
                user_id=user_id,
                expires_at=expires,
            )
        )
    session.execute(
        delete(RevokedAccessToken).where(
            RevokedAccessToken.expires_at < datetime.now(UTC)
        )
    )
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/customers/me", response_model=CustomerProfileResponse)
def read_customer_profile(customer: CurrentCustomer, response: Response) -> CustomerProfileResponse:
    response.headers["Cache-Control"] = "no-store"
    return _profile_response(customer)
