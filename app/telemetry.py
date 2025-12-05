"""
telemetry.py - Prometheus metrics and JWT verification for FastAPI
"""
from fastapi import Depends, HTTPException, status, Response
from fastapi.security import OAuth2PasswordBearer
import jwt
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from .config import settings

# Prometheus metrics
REQUEST_COUNT = Counter(
    "request_count", "Total number of requests", ["endpoint"]
)
REQUEST_LATENCY = Histogram(
    "request_latency_seconds", "Request latency", ["endpoint"]
)

def metrics_endpoint():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

# OAuth2/JWT logic
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

def verify_jwt(token: str = Depends(oauth2_scheme)):
    """
    FastAPI dependency to validate JWT. Uses HS256 with a secret from settings.
    For production, use RS256 and validate issuer/audience as needed.
    Security note: Never expose your secret in code or logs. Rotate secrets regularly.
    """
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
        if "sub" not in payload:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token: missing sub")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
