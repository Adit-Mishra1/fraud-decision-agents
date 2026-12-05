from app.config import Settings


def test_settings_read_environment(monkeypatch: object) -> None:
    # Settings uses Pydantic's environment source; monkeypatch is typed by pytest.
    import pytest

    assert isinstance(monkeypatch, pytest.MonkeyPatch)
    monkeypatch.setenv("APP_NAME", "Test API")
    assert Settings().app_name == "Test API"


def test_settings_have_safe_local_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.environment == "development"
    assert settings.database_url.startswith("sqlite:")
