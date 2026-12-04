from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from app.core.config import settings

# Handle SQLite (local dev/test only) vs PostgreSQL (Neon / production)
is_sqlite = settings.DATABASE_URL.startswith("sqlite")

if is_sqlite:
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

else:
    # Production PostgreSQL (Neon / pooled serverless compatible)
    engine = create_engine(
        settings.DATABASE_URL,
        pool_size=10,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=300,
        pool_pre_ping=True,
        isolation_level="READ COMMITTED"
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Dependency that yields a database session and ensures cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_health() -> dict:
    """Performs a live ping, dialect inspection, and Alembic revision check."""
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1")).scalar()
            dialect = engine.dialect.name
            alembic_rev = None
            try:
                alembic_rev = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
            except Exception:
                alembic_rev = None

            prod_invoicing_enabled = False
            prod_ack_enabled = False
            try:
                cnt = conn.execute(
                    text("SELECT COUNT(*) FROM academy_integration_configs WHERE production_invoicing_enabled = TRUE")
                ).scalar()
                prod_invoicing_enabled = bool(cnt and int(cnt) > 0)
            except Exception:
                prod_invoicing_enabled = False
            try:
                ack_cnt = conn.execute(
                    text("SELECT COUNT(*) FROM academy_integration_configs WHERE production_acknowledgements_enabled = TRUE")
                ).scalar()
                prod_ack_enabled = bool(ack_cnt and int(ack_cnt) > 0)
            except Exception:
                prod_ack_enabled = False

            storage_stats = {}
            if dialect == "postgresql":
                try:
                    db_bytes = conn.execute(text("SELECT pg_database_size(current_database())")).scalar()
                    blob_bytes = conn.execute(text("SELECT pg_total_relation_size('academy_pdf_blobs')")).scalar()
                    if db_bytes is not None:
                        db_mb = round(int(db_bytes) / (1024 * 1024), 2)
                        storage_stats = {
                            "db_size_bytes": int(db_bytes),
                            "db_size_mb": db_mb,
                            "pdf_blobs_bytes": int(blob_bytes or 0),
                            "free_tier_limit_mb": 512,
                            "utilization_pct": round((db_mb / 512.0) * 100.0, 2),
                        }
                except Exception:
                    storage_stats = {}

            return {
                "status": "healthy" if result == 1 else "unhealthy",
                "dialect": dialect,
                "is_production": dialect == "postgresql",
                "alembic_revision": alembic_rev,
                "pdf_storage": "postgresql_bytea" if dialect == "postgresql" else "sqlite_blob_and_disk",
                "academy_production_acknowledgements_enabled": prod_ack_enabled,
                "academy_production_invoicing_enabled": prod_invoicing_enabled,
                "pool_size": getattr(engine.pool, "size", lambda: None)() if hasattr(engine.pool, "size") else None,
                **({"storage": storage_stats} if storage_stats else {}),
            }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
            "dialect": engine.dialect.name,
        }

