from app.config import Settings


def test_allowed_origins_are_trimmed_and_trailing_slashes_removed():
    settings = Settings(allowed_origins=" https://geopulse.vercel.app/ , , https://geopulse.example ")

    assert settings.origins == ["https://geopulse.vercel.app", "https://geopulse.example"]
