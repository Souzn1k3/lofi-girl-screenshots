import html
import re

import pytest
from werkzeug.security import check_password_hash

from app import DEMO_PASSWORD, DEMO_USERNAME, create_app

VALID_SCREENSHOT_FORM = {
    "title": "Valid title",
    "description": "Valid description",
    "mood": "настроение",
    "image": "winter_love.png",
    "stream_id": "1",
}


def page(response):
    return html.unescape(response.get_data(as_text=True))


CSRF_PATTERN = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')


def extract_csrf_token(response):
    match = CSRF_PATTERN.search(response.get_data(as_text=True))
    assert match is not None, "csrf token not found in page"
    return match.group(1)


def register_user(client, username="intruder", password="secret123"):
    return client.post(
        "/register",
        data={"username": username, "password": password, "password_confirm": password},
    )


def test_public_auth_pages_are_available(client):
    login_page = client.get("/login")
    register_page = client.get("/register")

    assert login_page.status_code == 200
    assert "Демо-аккаунт" in page(login_page)
    assert register_page.status_code == 200
    assert "Регистрация" in page(register_page)


@pytest.mark.parametrize(
    "path",
    ["/", "/screenshots/1", "/screenshots/add", "/screenshots/1/edit"],
)
def test_protected_pages_redirect_anonymous_user(client, path):
    response = client.get(path)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_anonymous_delete_is_rejected(client, db):
    response = client.post("/screenshots/1/delete")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert db.execute("SELECT COUNT(*) FROM screenshots").fetchone()[0] == 3


def test_login_success_redirects_and_stores_user_in_session(client, db):
    demo_id = db.execute(
        "SELECT id FROM users WHERE username = ?", (DEMO_USERNAME,)
    ).fetchone()["id"]

    response = client.post(
        "/login", data={"username": "DEMO", "password": DEMO_PASSWORD}
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    with client.session_transaction() as sess:
        assert sess["user_id"] == demo_id

    home = client.get("/")
    assert home.status_code == 200
    assert "A Winter's Love" in page(home)


@pytest.mark.parametrize(
    "username, password, expected_error",
    [
        ("demo", "wrong-password", "Неверное имя пользователя или пароль."),
        ("unknown", "lofi1234", "Неверное имя пользователя или пароль."),
        ("", "lofi1234", "Введите имя пользователя и пароль."),
        ("demo", "", "Введите имя пользователя и пароль."),
    ],
)
def test_login_with_invalid_credentials_shows_error(
    client, username, password, expected_error
):
    response = client.post(
        "/login", data={"username": username, "password": password}
    )

    assert response.status_code == 200
    assert expected_error in page(response)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_register_creates_hashed_user_and_logs_in(client, db):
    response = register_user(client, username="new_fan")

    assert response.status_code == 302
    assert response.headers["Location"] == "/"

    row = db.execute("SELECT * FROM users WHERE username = 'new_fan'").fetchone()
    assert row is not None
    assert row["password_hash"] != "secret123"
    assert "secret123" not in row["password_hash"]
    assert check_password_hash(row["password_hash"], "secret123")

    with client.session_transaction() as sess:
        assert sess["user_id"] == row["id"]

    home = client.get("/")
    assert home.status_code == 200
    assert "Пока нет ни одного скриншота" in page(home)


def test_register_rejects_duplicate_username(client, db):
    response = register_user(client, username="DEMO")

    assert response.status_code == 200
    assert "Пользователь с таким именем уже существует." in page(response)
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


@pytest.mark.parametrize(
    "data, expected_error",
    [
        (
            {
                "username": "ab",
                "password": "secret123",
                "password_confirm": "secret123",
            },
            "Имя пользователя должно содержать минимум 3 символа.",
        ),
        (
            {
                "username": "bad name",
                "password": "secret123",
                "password_confirm": "secret123",
            },
            "Имя пользователя может содержать только латинские буквы, цифры и знак подчёркивания.",
        ),
        (
            {
                "username": "validuser",
                "password": "12345",
                "password_confirm": "12345",
            },
            "Пароль должен содержать минимум 6 символов.",
        ),
        (
            {
                "username": "validuser",
                "password": "secret123",
                "password_confirm": "secret124",
            },
            "Пароли не совпадают.",
        ),
    ],
)
def test_register_rejects_invalid_data(client, db, data, expected_error):
    response = client.post("/register", data=data)

    assert response.status_code == 200
    assert expected_error in page(response)
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


def test_detail_shows_own_screenshot_with_stream_info(auth_client):
    response = auth_client.get("/screenshots/2")

    assert response.status_code == 200
    text = page(response)
    assert "Submerge" in text
    assert "Study With Me" in text
    assert "https://www.youtube.com/watch?v=qGohtGC5Rtk" in text
    assert "Редактировать" in text


def test_edit_form_is_prefilled_with_current_values(auth_client):
    response = auth_client.get("/screenshots/1/edit")

    assert response.status_code == 200
    text = page(response)
    assert 'value="A Winter\'s Love"' in text
    assert 'value="зимний вечер"' in text
    assert '<option value="winter_love.png" selected>' in text


def test_detail_of_missing_screenshot_returns_404(auth_client):
    response = auth_client.get("/screenshots/999")

    assert response.status_code == 404
    assert "не найдены" in page(response)


def test_foreign_screenshot_is_forbidden_for_other_user(second_client, db):
    assert register_user(second_client).status_code == 302

    own_home = page(second_client.get("/"))
    assert "Пока нет ни одного скриншота" in own_home
    assert "A Winter's Love" not in own_home

    detail = second_client.get("/screenshots/1")
    assert detail.status_code == 403
    assert "Доступ запрещён" in page(detail)

    edit_page = second_client.get("/screenshots/1/edit")
    assert edit_page.status_code == 403

    edit_post = second_client.post(
        "/screenshots/1/edit",
        data={
            "title": "Hacked",
            "description": "Hacked",
            "mood": "",
            "image": "",
            "stream_id": "",
        },
    )
    assert edit_post.status_code == 403

    delete_post = second_client.post("/screenshots/1/delete")
    assert delete_post.status_code == 403

    row = db.execute(
        "SELECT title, description FROM screenshots WHERE id = 1"
    ).fetchone()
    assert row["title"] == "A Winter's Love"
    assert row["description"].startswith("Праздничный вечер")


def test_add_screenshot_creates_database_row(auth_client, db):
    response = auth_client.post(
        "/screenshots/add",
        data={
            "title": "Night Drive",
            "description": "Неоновая дорога",
            "mood": "ночь",
            "image": "winter_love.png",
            "stream_id": "2",
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/"

    row = db.execute(
        "SELECT * FROM screenshots WHERE title = 'Night Drive'"
    ).fetchone()
    assert row is not None
    demo_id = db.execute(
        "SELECT id FROM users WHERE username = ?", (DEMO_USERNAME,)
    ).fetchone()["id"]
    assert row["user_id"] == demo_id
    assert row["description"] == "Неоновая дорога"
    assert row["mood"] == "ночь"
    assert row["image"] == "winter_love.png"
    assert row["stream_id"] == 2
    assert db.execute("SELECT COUNT(*) FROM screenshots").fetchone()[0] == 4

    home = page(auth_client.get("/"))
    assert "Night Drive" in home


@pytest.mark.parametrize(
    "changes, expected_error",
    [
        ({"title": "   "}, "Укажите название скриншота."),
        ({"description": ""}, "Укажите описание скриншота."),
        ({"title": "t" * 121}, "Название не должно быть длиннее 120 символов."),
        (
            {"image": "virus.exe"},
            "Выбранное изображение не найдено в папке static/images.",
        ),
        ({"stream_id": "999"}, "Выбранный стрим не найден."),
        ({"stream_id": "abc"}, "Некорректный стрим."),
    ],
)
def test_add_screenshot_with_invalid_data_shows_errors(
    auth_client, db, changes, expected_error
):
    data = dict(VALID_SCREENSHOT_FORM)
    data.update(changes)

    response = auth_client.post("/screenshots/add", data=data)

    assert response.status_code == 200
    text = page(response)
    assert expected_error in text
    assert db.execute("SELECT COUNT(*) FROM screenshots").fetchone()[0] == 3
    if "title" not in changes:
        assert 'value="Valid title"' in text
    if "description" not in changes:
        assert "Valid description" in text


def test_edit_screenshot_updates_database_row(auth_client, db):
    response = auth_client.post(
        "/screenshots/1/edit",
        data={
            "title": "Winter Updated",
            "description": "Обновлённое описание",
            "mood": "зима",
            "image": "submerge.png",
            "stream_id": "3",
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/screenshots/1"

    row = db.execute("SELECT * FROM screenshots WHERE id = 1").fetchone()
    assert row["title"] == "Winter Updated"
    assert row["description"] == "Обновлённое описание"
    assert row["mood"] == "зима"
    assert row["image"] == "submerge.png"
    assert row["stream_id"] == 3

    detail = page(auth_client.get("/screenshots/1"))
    assert "Winter Updated" in detail
    assert "asian lofi radio" in detail


def test_edit_screenshot_with_invalid_data_keeps_old_values(auth_client, db):
    response = auth_client.post(
        "/screenshots/1/edit",
        data={
            "title": "",
            "description": "Новое описание, которое надо сохранить в форме",
            "mood": "тест",
            "image": "winter_love.png",
            "stream_id": "1",
        },
    )

    assert response.status_code == 200
    text = page(response)
    assert "Укажите название скриншота." in text
    assert "Новое описание, которое надо сохранить в форме" in text
    assert 'value="тест"' in text

    row = db.execute(
        "SELECT title, description FROM screenshots WHERE id = 1"
    ).fetchone()
    assert row["title"] == "A Winter's Love"
    assert row["description"].startswith("Праздничный вечер")


def test_delete_screenshot_removes_row_from_database(auth_client, db):
    response = auth_client.post("/screenshots/3/delete")

    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    assert db.execute("SELECT * FROM screenshots WHERE id = 3").fetchone() is None
    assert db.execute("SELECT COUNT(*) FROM screenshots").fetchone()[0] == 2
    assert auth_client.get("/screenshots/3").status_code == 404


def test_delete_requires_post(auth_client, db):
    response = auth_client.get("/screenshots/1/delete")

    assert response.status_code == 405
    assert db.execute("SELECT * FROM screenshots WHERE id = 1").fetchone() is not None


def test_delete_missing_screenshot_returns_404(auth_client):
    response = auth_client.post("/screenshots/999/delete")

    assert response.status_code == 404


@pytest.mark.parametrize(
    "query, present, absent",
    [
        ("winter", ["A Winter's Love"], ["Submerge", "Sakura and Fuji"]),
        ("библиотека", ["Submerge"], ["A Winter's Love", "Sakura and Fuji"]),
        ("fuji", ["Sakura and Fuji"], ["A Winter's Love", "Submerge"]),
    ],
)
def test_search_finds_screenshots_by_title_and_description(
    auth_client, query, present, absent
):
    response = auth_client.get("/", query_string={"q": query})

    assert response.status_code == 200
    text = page(response)
    for marker in present:
        assert marker in text
    for marker in absent:
        assert marker not in text


def test_search_without_results_shows_message(auth_client):
    response = auth_client.get("/", query_string={"q": "такого-точно-нет"})

    assert response.status_code == 200
    text = page(response)
    assert "Ничего не найдено" in text
    assert "A Winter's Love" not in text
    assert "Найдено: 0 из 3" in text


@pytest.mark.parametrize(
    "params, present, absent",
    [
        (
            {"mood": "учёба"},
            ["Submerge"],
            ["A Winter's Love", "Sakura and Fuji"],
        ),
        (
            {"stream": "3"},
            ["Sakura and Fuji"],
            ["A Winter's Love", "Submerge"],
        ),
        (
            {"mood": "весна", "stream": "3"},
            ["Sakura and Fuji"],
            ["A Winter's Love", "Submerge"],
        ),
    ],
)
def test_filter_screenshots_by_mood_and_stream(auth_client, params, present, absent):
    response = auth_client.get("/", query_string=params)

    assert response.status_code == 200
    text = page(response)
    for marker in present:
        assert marker in text
    for marker in absent:
        assert marker not in text


@pytest.mark.parametrize(
    "sort_value, expected_order",
    [
        ("new", ["Sakura and Fuji", "Submerge", "A Winter's Love"]),
        ("old", ["A Winter's Love", "Submerge", "Sakura and Fuji"]),
        ("title_asc", ["A Winter's Love", "Sakura and Fuji", "Submerge"]),
        ("title_desc", ["Submerge", "Sakura and Fuji", "A Winter's Love"]),
        ("unknown", ["Sakura and Fuji", "Submerge", "A Winter's Love"]),
    ],
)
def test_sorting_screenshots(auth_client, db, sort_value, expected_order):
    db.execute(
        "UPDATE screenshots SET created_at = '2026-01-01 10:00:00' WHERE id = 1"
    )
    db.execute(
        "UPDATE screenshots SET created_at = '2026-01-02 10:00:00' WHERE id = 2"
    )
    db.execute(
        "UPDATE screenshots SET created_at = '2026-01-03 10:00:00' WHERE id = 3"
    )

    response = auth_client.get("/", query_string={"sort": sort_value})

    assert response.status_code == 200
    text = page(response)
    positions = [text.find(title) for title in expected_order]
    assert all(position != -1 for position in positions)
    assert positions == sorted(positions)


def test_logout_clears_session(auth_client):
    response = auth_client.post("/logout")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")

    with auth_client.session_transaction() as sess:
        assert "user_id" not in sess

    assert auth_client.get("/").status_code == 302


def test_unicode_digit_stream_filter_is_ignored(auth_client):
    response = auth_client.get("/", query_string={"stream": "²"})

    assert response.status_code == 200
    text = page(response)
    assert "A Winter's Love" in text
    assert "Submerge" in text
    assert "Sakura and Fuji" in text


@pytest.mark.parametrize("query", ["Библиотека", "БИБЛИОТЕКА", "библиотека"])
def test_search_is_case_insensitive_for_cyrillic(auth_client, query):
    response = auth_client.get("/", query_string={"q": query})

    assert response.status_code == 200
    text = page(response)
    assert "Submerge" in text
    assert "A Winter's Love" not in text
    assert "Sakura and Fuji" not in text


@pytest.mark.parametrize("query", ["%", "_"])
def test_search_treats_like_wildcards_as_plain_text(auth_client, query):
    response = auth_client.get("/", query_string={"q": query})

    assert response.status_code == 200
    text = page(response)
    assert "Ничего не найдено" in text
    assert "A Winter's Love" not in text


def test_search_finds_literal_percent_sign(auth_client, db):
    db.execute(
        """
        INSERT INTO screenshots (user_id, title, description, mood, image)
        SELECT id, '100% Lofi', 'desc', '', ''
        FROM users WHERE username = ?
        """,
        (DEMO_USERNAME,),
    )

    response = auth_client.get("/", query_string={"q": "100%"})

    assert response.status_code == 200
    text = page(response)
    assert "100% Lofi" in text
    assert "A Winter's Love" not in text


def test_csrf_rejects_post_without_token(csrf_client):
    response = csrf_client.post(
        "/login", data={"username": DEMO_USERNAME, "password": DEMO_PASSWORD}
    )

    assert response.status_code == 400
    assert "не прошла проверку безопасности" in page(response)
    with csrf_client.session_transaction() as sess:
        assert "user_id" not in sess


def test_csrf_token_from_form_allows_login(csrf_client):
    login_page = csrf_client.get("/login")
    token = extract_csrf_token(login_page)

    response = csrf_client.post(
        "/login",
        data={
            "username": DEMO_USERNAME,
            "password": DEMO_PASSWORD,
            "csrf_token": token,
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    with csrf_client.session_transaction() as sess:
        assert "user_id" in sess


@pytest.mark.parametrize(
    "path", ["/", "/screenshots/1", "/screenshots/1/edit", "/screenshots/add"]
)
def test_post_forms_contain_csrf_token(auth_client, path):
    response = auth_client.get(path)

    assert response.status_code == 200
    assert 'name="csrf_token"' in page(response)


def test_deleted_demo_screenshots_are_not_reseeded_after_restart(
    app, auth_client, db, db_path
):
    for screenshot_id in (1, 2, 3):
        response = auth_client.post(f"/screenshots/{screenshot_id}/delete")
        assert response.status_code == 302
    assert db.execute("SELECT COUNT(*) FROM screenshots").fetchone()[0] == 0

    restarted_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": app.config["SECRET_KEY"],
            "DATABASE": db_path,
            "SESSION_DIR": app.config["SESSION_DIR"],
            "IMAGES_DIR": app.config["IMAGES_DIR"],
            "WTF_CSRF_ENABLED": False,
        }
    )
    restarted_client = restarted_app.test_client()
    login = restarted_client.post(
        "/login", data={"username": DEMO_USERNAME, "password": DEMO_PASSWORD}
    )
    assert login.status_code == 302

    response = restarted_client.get("/")
    assert response.status_code == 200
    assert "Пока нет ни одного скриншота" in page(response)
    assert db.execute("SELECT COUNT(*) FROM screenshots").fetchone()[0] == 0
