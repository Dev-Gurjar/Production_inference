# app/config.py - lightweight env-driven settings (no pydantic dependency)
import os

def _int_env(name: str, default: int) -> int:
    v = os.environ.get(name)
    try:
        return int(v) if v is not None else default
    except Exception:
        return default

class Settings:
    BATCH_SIZE = _int_env("BATCH_SIZE", 8)
    BATCH_MAX_DELAY_MS = _int_env("BATCH_MAX_DELAY_MS", 50)
    REQUEST_TIMEOUT_S = _int_env("REQUEST_TIMEOUT_S", 30)
    JWT_SECRET = os.environ.get("JWT_SECRET", "doingforjob")
    METRICS_PORT = _int_env("METRICS_PORT", 8001)

settings = Settings()
