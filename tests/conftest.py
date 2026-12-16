import os
import sqlite3
import sys

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import DEMO_PASSWORD, DEMO_USERNAME, create_app


@pytest.fixture
def app(tmp_path):
    """Тестовое приложение с отдельными БД, сессиями и папкой картинок в tmp_path."""
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    for name in ("winter_love.png", "submerge.png", "sakura_fuji.png"):
        (images_dir / name).write_bytes(b"fake image")
    (images_dir / "notes.txt").write_text("not an image", encoding="utf-8")

    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "DATABASE": str(tmp_path / "test.db"),
            "SESSION_FILE_DIR": str(tmp_path / "sessions"),
            "IMAGES_DIR": str(images_dir),
        }
    )
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def second_client(app):
    return app.test_client()


@pytest.fixture
def auth_client(client):
    response = client.post(
        "/login",
        data={"username": DEMO_USERNAME, "password": DEMO_PASSWORD},
    )
    assert response.status_code == 302
    return client


@pytest.fixture
def db_path(app):
    return app.config["DATABASE"]


@pytest.fixture
def db(db_path):
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.isolation_level = None
    yield connection
    connection.close()
