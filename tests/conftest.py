import os
import sqlite3
import sys

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import DEMO_PASSWORD, DEMO_USERNAME, create_app


def build_test_app(base_dir, **overrides):
    """Создаёт тестовое приложение с изолированными БД, сессиями и картинками."""
    base_dir = os.fspath(base_dir)
    os.makedirs(base_dir, exist_ok=True)
    images_dir = os.path.join(base_dir, "images")
    os.makedirs(images_dir, exist_ok=True)
    for name in ("winter_love.png", "submerge.png", "sakura_fuji.png"):
        with open(os.path.join(images_dir, name), "wb") as handle:
            handle.write(b"fake image")
    with open(os.path.join(images_dir, "notes.txt"), "w", encoding="utf-8") as handle:
        handle.write("not an image")

    config = {
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "DATABASE": os.path.join(base_dir, "test.db"),
        "SESSION_DIR": os.path.join(base_dir, "sessions"),
        "IMAGES_DIR": images_dir,
        "WTF_CSRF_ENABLED": False,
    }
    config.update(overrides)
    return create_app(config)


@pytest.fixture
def app(tmp_path):
    """Тестовое приложение с отдельными БД, сессиями и папкой картинок в tmp_path."""
    return build_test_app(tmp_path)


@pytest.fixture
def csrf_app(tmp_path):
    """Тестовое приложение с включённой CSRF-защитой форм."""
    return build_test_app(tmp_path / "csrf", WTF_CSRF_ENABLED=True)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def csrf_client(csrf_app):
    return csrf_app.test_client()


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
