"""Unit tests for core configuration settings."""

import os
from pathlib import Path
from unittest import mock

from app.core.config import Settings, get_settings


def test_default_settings() -> None:
    """Verify default setting values when no env vars provided."""
    settings = Settings()
    assert settings.env == "development"
    assert settings.host == "0.0.0.0"
    assert settings.port == 8000
    assert settings.log_level == "INFO"
    assert settings.embed_worker is False
    assert str(settings.data_dir).endswith("config") or settings.data_dir.name == "config"
    assert settings.render_device.name == "renderD128"


def test_env_override() -> None:
    """Verify settings parse HEARTH_ prefixed environment variables."""
    with mock.patch.dict(
        os.environ,
        {
            "HEARTH_ENV": "production",
            "HEARTH_PORT": "9000",
            "HEARTH_LOG_LEVEL": "DEBUG",
            "HEARTH_EMBED_WORKER": "true",
        },
    ):
        settings = Settings()
        assert settings.env == "production"
        assert settings.port == 9000
        assert settings.log_level == "DEBUG"
        assert settings.embed_worker is True


def test_get_settings_cached() -> None:
    """Verify get_settings returns consistent settings instance."""
    s1 = get_settings()
    s2 = get_settings()
    assert s1 is s2


def test_plugin_directories_defaults() -> None:
    """Verify default plugin directories."""
    settings = Settings()
    assert settings.user_plugins_dir == settings.data_dir / "plugins"
    assert settings.core_plugins_dir.name == "plugins"


def test_plugin_directories_overrides() -> None:
    """Verify explicit plugin directories overrides."""
    from pathlib import Path

    custom_user = Path("/custom/plugins")
    custom_builtin = Path("/custom/builtin")
    settings = Settings(plugins_dir=custom_user, builtin_plugins_dir=custom_builtin)
    assert settings.user_plugins_dir == custom_user
    assert settings.core_plugins_dir == custom_builtin


def test_storage_directories_default_to_data_volume() -> None:
    """Verify caches and backups default to the persistent /data volume."""
    settings = Settings(data_dir=Path("/config"), transcode_dir=Path("/transcode"))
    assert settings.images_dir == Path("/data/cache/images")
    assert settings.comics_dir == Path("/data/cache/comics")
    assert settings.trickplay_root == Path("/data/trickplay")
    assert settings.backups_dir == Path("/data/backups")


def test_storage_directories_accept_overrides() -> None:
    """Verify cache and backup directories can move to custom paths."""
    settings = Settings(
        data_dir=Path("/config"),
        transcode_dir=Path("/transcode"),
        image_cache_dir=Path("/custom/cache/images"),
        comic_cache_dir=Path("/custom/cache/comics"),
        trickplay_dir=Path("/custom/trickplay"),
        backup_dir=Path("/custom/backups"),
    )
    assert settings.images_dir == Path("/custom/cache/images")
    assert settings.comics_dir == Path("/custom/cache/comics")
    assert settings.trickplay_root == Path("/custom/trickplay")
    assert settings.backups_dir == Path("/custom/backups")


def test_provider_user_agent_tracks_version() -> None:
    """Provider integrations must announce the running version."""
    from app import __version__
    from app.core.useragent import USER_AGENT

    assert __version__ in USER_AGENT
    assert "HearthMediaServer/" in USER_AGENT
    assert Settings().musicbrainz_user_agent == USER_AGENT
