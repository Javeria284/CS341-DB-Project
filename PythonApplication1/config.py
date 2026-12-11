import os

# Database connection settings.
# Put your own password in config_local.py (not uploaded to GitHub), e.g.
#     DB_PASSWORD = "your_password"
#     SECRET_KEY = "any-long-random-text"
# or set the environment variables DB_PASSWORD / SECRET_KEY.
try:
    import config_local as _local
except ImportError:
    _local = None


def _get(name, default):
    return os.environ.get(name) or getattr(_local, name, None) or default


if os.environ.get("DATABASE_URL"):      # hosted database (e.g. Neon on Vercel)
    DB = dict(dsn=os.environ["DATABASE_URL"])
else:
    DB = dict(
        host=_get("DB_HOST", "localhost"),
        port=int(_get("DB_PORT", "5432")),
        dbname=_get("DB_NAME", "pharma_db"),
        user=_get("DB_USER", "postgres"),
        password=_get("DB_PASSWORD", "your_postgres_password"),
    )

SECRET_KEY = _get("SECRET_KEY", "change-this-secret-key")
