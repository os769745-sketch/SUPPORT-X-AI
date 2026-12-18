import os


class ConfigurationError(RuntimeError):
    pass


def get_database_url() -> str:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ConfigurationError("DATABASE_URL is not configured.")
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if database_url.startswith(("postgresql+psycopg://", "sqlite:")):
        return database_url
    raise ConfigurationError("DATABASE_URL must use PostgreSQL with psycopg.")


def get_jwt_secret_key() -> str:
    secret_key = os.getenv("JWT_SECRET_KEY", "")
    if len(secret_key.encode("utf-8")) < 32:
        raise ConfigurationError("JWT_SECRET_KEY must contain at least 32 bytes.")
    return secret_key


def get_access_token_minutes() -> int:
    value = os.getenv("JWT_ACCESS_TOKEN_MINUTES", "15")
    try:
        minutes = int(value)
    except ValueError as error:
        raise ConfigurationError("JWT_ACCESS_TOKEN_MINUTES must be an integer.") from error
    if not 1 <= minutes <= 60:
        raise ConfigurationError("JWT_ACCESS_TOKEN_MINUTES must be between 1 and 60.")
    return minutes
