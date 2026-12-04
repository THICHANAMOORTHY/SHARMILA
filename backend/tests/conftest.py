import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["APP_ENV"] = "test"
os.environ["DEV_AUTH_MODE"] = "true"
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_ANON_KEY"] = ""
os.environ["DATABASE_URL"] = ""
os.environ["LOCAL_SQLITE_PATH"] = str(BACKEND_DIR / "test_batterychain.db")
os.environ["REPORTS_DIRECTORY"] = str(BACKEND_DIR / "test_generated_reports")

from app.authentication import dev_seed  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    test_db = BACKEND_DIR / "test_batterychain.db"
    if test_db.exists():
        test_db.unlink()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        dev_seed.seed_development_environment(db)
    finally:
        db.close()
    yield
    engine.dispose()
    if test_db.exists():
        test_db.unlink()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
