import os
from sqlmodel import create_engine
from app.config.settings import settings


def get_cloud_sql_engine():
      """Create engine for Google Cloud SQL"""
      if os.environ.get("GAE_ENV", "").startswith("standard") or os.environ.get("K_SERVICE"):
          unix_socket = f"/cloudsql/{settings.CLOUD_SQL_CONNECTION_NAME}"
          engine = create_engine(
              f"postgresql://{settings.CLOUD_SQL_DB_USER}:{settings.CLOUD_SQL_DB_PASSWORD}@/{settings.CLOUD_SQL_DB_NAME}",
              connect_args={"host": unix_socket},
              pool_pre_ping=True,
              pool_size=10,
              max_overflow=20
          )
      else:
          engine = create_engine(settings.database_url)

      return engine
