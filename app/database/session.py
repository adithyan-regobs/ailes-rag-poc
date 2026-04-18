from sqlmodel import create_engine, Session
from app.config.settings import settings
import os
import logging

logger = logging.getLogger(__name__)

is_cloud_run = os.environ.get("K_SERVICE") is not None

if is_cloud_run:
    unix_socket = f"/cloudsql/{settings.CLOUD_SQL_CONNECTION_NAME}"
    database_url = f"postgresql://{settings.CLOUD_SQL_DB_USER}:{settings.CLOUD_SQL_DB_PASSWORD}@/{settings.CLOUD_SQL_DB_NAME}?host={unix_socket}"
    
    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=20,              # Optimized for summary workers + API requests
        max_overflow=15,           # Controlled overflow for burst traffic  
        pool_timeout=5,            # Fast timeout to avoid blocking
        pool_recycle=3600,         # Recycle connections every hour
        pool_reset_on_return='commit',  # Reset on return
        connect_args={
            "connect_timeout": 3,   # Quick connection timeout
            "application_name": "ailes-backend-summary",
            "options": "-c statement_timeout=10000 -c lock_timeout=3000", # 10s query, 3s lock timeout
            "keepalives": 1,
            "keepalives_idle": 30,
            "keepalives_interval": 10,
            "keepalives_count": 5
        },
        echo=False                 # Disable SQL logging in production
    )
else:
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=20,              # Optimized for summary workers + API requests
        max_overflow=15,           # Controlled overflow for burst traffic
        pool_timeout=5,            # Fast timeout to avoid blocking
        pool_recycle=3600,         # Recycle connections every hour
        pool_reset_on_return='commit',
        connect_args={
            "connect_timeout": 3,   # Quick connection timeout
            "application_name": "ailes-backend-summary",
            "options": "-c statement_timeout=10000 -c lock_timeout=3000"  # 10s query, 3s lock timeout
        },
        echo=False
    )

def get_db():
    """Dependency to get database session with optimized connection handling"""
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Database session error: {e}")
        raise
    finally:
        session.close()