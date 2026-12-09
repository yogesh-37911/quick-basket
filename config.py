import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "quickbasket-dev-secret-key-3b8a1f2e")
    DATABASE_URL = os.getenv("DATABASE_URL")
    
    # Oracle DB Config
    ORACLE_USER = os.getenv("ORACLE_USER", "qb_app")
    ORACLE_PASSWORD = os.getenv("ORACLE_PASSWORD", "qb_app_password")
    ORACLE_HOST = os.getenv("ORACLE_HOST", "localhost")
    ORACLE_PORT = os.getenv("ORACLE_PORT", "1521")
    ORACLE_SERVICE = os.getenv("ORACLE_SERVICE", "FREEPDB1")
    ORACLE_DSN = os.getenv("ORACLE_DSN", f"{ORACLE_HOST}:{ORACLE_PORT}/{ORACLE_SERVICE}")
    
    # Fallback to local development simulation if Oracle is offline
    DB_FALLBACK_DEV = os.getenv("DB_FALLBACK_DEV", "True").lower() in ("true", "1", "yes")
