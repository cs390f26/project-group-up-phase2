import os
import re


def ensure_settings() -> dict:
    """Use DynamoDB Local unless production is explicitly selected."""
    environment = os.getenv("APP_ENV", "development")
    if environment not in ("development", "production"):
        raise RuntimeError("APP_ENV must be development or production")

    endpoint = None
    origins = ""
    if environment == "development":
        endpoint = os.getenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8000")
        if not re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:[0-9]{1,5})?/?", endpoint):
            raise RuntimeError("Development requires a local DynamoDB endpoint")
        origins = "http://localhost:8080,http://127.0.0.1:8080"

    return {
        "APP_ENV": environment,
        "EVENTS_TABLE_NAME": os.getenv("EVENTS_TABLE_NAME", "Events"),
        "DYNAMODB_ENDPOINT_URL": endpoint,
        "AWS_DEFAULT_REGION": os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        "CORS_ORIGINS": [
            origin.strip() for origin in os.getenv("CORS_ORIGINS", origins).split(",")
            if origin.strip()
        ],
    }


def local_settings() -> dict:
    """Guard tests and sample data operations before creating any AWS client."""
    settings = ensure_settings()
    if settings["APP_ENV"] != "development":
        raise RuntimeError("This operation requires development mode and DynamoDB Local")
    return settings
