from app.core.config import Settings


def make_settings(**overrides):
    values = {
        "database_url": "postgresql://user:pass@localhost:5432/atlas",
        "google_api_key": "g",
        "model_name": "m",
        "tavily_api_key": "t",
        "e2b_api_key": "e",
    }
    values.update(overrides)
    return Settings(**values)


def test_database_urls_are_driver_specific():
    settings = make_settings()

    assert (
        settings.sqlalchemy_url
        == "postgresql+psycopg://user:pass@localhost:5432/atlas"
    )
    assert settings.postgres_dsn == "postgresql://user:pass@localhost:5432/atlas"


def test_database_urls_accept_sqlalchemy_driver_prefix():
    settings = make_settings(
        database_url="postgresql+psycopg://user:pass@localhost:5432/atlas"
    )

    assert (
        settings.sqlalchemy_url
        == "postgresql+psycopg://user:pass@localhost:5432/atlas"
    )
    assert settings.postgres_dsn == "postgresql://user:pass@localhost:5432/atlas"


def test_cors_origins_parse_comma_separated_value():
    settings = make_settings(
        cors_origins="http://localhost:3000, https://app.example.com"
    )

    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://app.example.com",
    ]
