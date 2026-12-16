import pytest

from app import (
    SORT_OPTIONS,
    escape_like,
    get_available_images,
    normalize_sort,
    parse_stream_id,
    validate_login_form,
    validate_registration,
    validate_screenshot_fields,
)

AVAILABLE_IMAGES = ["sakura_fuji.png", "submerge.png", "winter_love.png"]


def test_validate_registration_accepts_valid_data():
    username, errors = validate_registration("  lofi_fan  ", "secret123", "secret123")

    assert errors == []
    assert username == "lofi_fan"


@pytest.mark.parametrize(
    "username, expected_errors",
    [
        ("ab", ["Имя пользователя должно содержать минимум 3 символа."]),
        ("abc", []),
        ("a" * 50, []),
        ("a" * 51, ["Имя пользователя не должно быть длиннее 50 символов."]),
        ("   ", ["Имя пользователя должно содержать минимум 3 символа."]),
        (
            "bad name",
            [
                "Имя пользователя может содержать только латинские буквы, цифры и знак подчёркивания."
            ],
        ),
        (
            "user-name",
            [
                "Имя пользователя может содержать только латинские буквы, цифры и знак подчёркивания."
            ],
        ),
        (
            "имя_пользователя",
            [
                "Имя пользователя может содержать только латинские буквы, цифры и знак подчёркивания."
            ],
        ),
        ("lofi_fan_123", []),
    ],
)
def test_validate_registration_username_boundaries(username, expected_errors):
    _, errors = validate_registration(username, "secret123", "secret123")

    assert errors == expected_errors


@pytest.mark.parametrize(
    "password, password_confirm, expected_errors",
    [
        ("12345", "12345", ["Пароль должен содержать минимум 6 символов."]),
        ("123456", "123456", []),
        ("secret123", "secret124", ["Пароли не совпадают."]),
        (
            "123",
            "321",
            [
                "Пароль должен содержать минимум 6 символов.",
                "Пароли не совпадают.",
            ],
        ),
    ],
)
def test_validate_registration_password_boundaries(
    password, password_confirm, expected_errors
):
    _, errors = validate_registration("valid_user", password, password_confirm)

    assert errors == expected_errors


@pytest.mark.parametrize(
    "username, password",
    [
        ("", ""),
        ("demo", ""),
        ("", "lofi1234"),
        ("   ", "lofi1234"),
    ],
)
def test_validate_login_form_requires_both_fields(username, password):
    _, errors = validate_login_form(username, password)

    assert errors == ["Введите имя пользователя и пароль."]


def test_validate_login_form_accepts_filled_fields():
    username, errors = validate_login_form("  demo  ", "lofi1234")

    assert username == "demo"
    assert errors == []


def test_validate_screenshot_fields_accepts_valid_data_and_strips_values():
    values, errors = validate_screenshot_fields(
        "  My screenshot  ",
        "  Cozy evening  ",
        "  cozy  ",
        " winter_love.png ",
        AVAILABLE_IMAGES,
    )

    assert errors == []
    assert values == {
        "title": "My screenshot",
        "description": "Cozy evening",
        "mood": "cozy",
        "image": "winter_love.png",
    }


@pytest.mark.parametrize(
    "title, description, mood, image, expected_error",
    [
        ("", "Описание", "", "", "Укажите название скриншота."),
        ("   ", "Описание", "", "", "Укажите название скриншота."),
        ("Название", "", "", "", "Укажите описание скриншота."),
        ("Название", "   ", "", "", "Укажите описание скриншота."),
        (
            "Название",
            "Описание",
            "",
            "virus.exe",
            "Выбранное изображение не найдено в папке static/images.",
        ),
    ],
)
def test_validate_screenshot_fields_rejects_invalid_input(
    title, description, mood, image, expected_error
):
    _, errors = validate_screenshot_fields(
        title, description, mood, image, AVAILABLE_IMAGES
    )

    assert expected_error in errors


@pytest.mark.parametrize(
    "title_length, description_length, mood_length, expected_errors",
    [
        (120, 1000, 60, []),
        (121, 1000, 60, ["Название не должно быть длиннее 120 символов."]),
        (120, 1001, 60, ["Описание не должно быть длиннее 1000 символов."]),
        (120, 1000, 61, ["Настроение не должно быть длиннее 60 символов."]),
        (
            121,
            1001,
            61,
            [
                "Название не должно быть длиннее 120 символов.",
                "Описание не должно быть длиннее 1000 символов.",
                "Настроение не должно быть длиннее 60 символов.",
            ],
        ),
    ],
)
def test_validate_screenshot_fields_length_boundaries(
    title_length, description_length, mood_length, expected_errors
):
    _, errors = validate_screenshot_fields(
        "t" * title_length,
        "d" * description_length,
        "m" * mood_length,
        "",
        [],
    )

    assert errors == expected_errors


@pytest.mark.parametrize(
    "raw, expected_stream_id, expected_error",
    [
        ("", None, None),
        ("   ", None, None),
        ("2", 2, None),
        (" 15 ", 15, None),
        ("abc", None, "Некорректный стрим."),
        ("1.5", None, "Некорректный стрим."),
    ],
)
def test_parse_stream_id(raw, expected_stream_id, expected_error):
    stream_id, error = parse_stream_id(raw)

    assert stream_id == expected_stream_id
    assert error == expected_error


@pytest.mark.parametrize("value", list(SORT_OPTIONS))
def test_normalize_sort_keeps_known_options(value):
    assert normalize_sort(value) == value


@pytest.mark.parametrize(
    "value",
    [None, "", "   ", "unknown", "NEW", "old; DROP TABLE screenshots"],
)
def test_normalize_sort_falls_back_to_new(value):
    assert normalize_sort(value) == "new"


@pytest.mark.parametrize(
    "value, expected",
    [
        ("plain", "plain"),
        ("100%", "100\\%"),
        ("my_shot", "my\\_shot"),
        ("back\\slash", "back\\\\slash"),
        ("%_\\", "\\%\\_\\\\"),
    ],
)
def test_escape_like_escapes_wildcards(value, expected):
    assert escape_like(value) == expected


def test_get_available_images_filters_extensions_and_sorts(tmp_path):
    for name in (
        "sakura_fuji.png",
        "Winter.JPG",
        "photo.jpeg",
        "anim.gif",
        "pic.webp",
        "notes.txt",
        "program.exe",
        "noext",
    ):
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "folder.png").mkdir()

    assert get_available_images(str(tmp_path)) == [
        "Winter.JPG",
        "anim.gif",
        "photo.jpeg",
        "pic.webp",
        "sakura_fuji.png",
    ]


def test_get_available_images_returns_empty_list_for_missing_directory(tmp_path):
    assert get_available_images(str(tmp_path / "missing")) == []
    assert get_available_images("") == []
