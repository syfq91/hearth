"""Application configuration and settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.useragent import USER_AGENT


class Settings(BaseSettings):
    """Hearth application settings parsed from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="HEARTH_",
        case_sensitive=False,
        env_file=".env",
        extra="ignore",
    )

    env: Literal["development", "production", "testing"] = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"
    metrics_enabled: bool = False
    # Optional build/pre-release metadata injected at container build time.
    build: str | None = None
    commit: str | None = None

    # Filesystem directories
    data_dir: Path = Path("/config")
    transcode_dir: Path = Path("/transcode")
    trickplay_dir: Path = Path("/data/trickplay")
    backup_dir: Path = Path("/data/backups")
    media_dir: Path = Path("/media")
    db_path: Path = Path("/config/hearth.db")
    db_pool_size: int = 5
    db_max_overflow: int = 10

    # Hardware devices
    render_device: Path = Path("/dev/dri/renderD128")
    vainfo_binary: str = "vainfo"
    ffmpeg_binary: str = "ffmpeg"

    # Transcoding
    transcode_force_software: bool = False
    transcode_complex_subtitles: bool = False
    transcode_max_hw_sessions: int = 4
    transcode_max_sw_sessions: int = 4
    transcode_idle_timeout_seconds: float = 60.0
    transcode_segment_duration_seconds: int = 4
    # Encode a shorter opening segment so the player can start before a full
    # segment exists. 0, or any value >= the segment duration, disables it.
    transcode_first_segment_duration_seconds: float = 2.0
    transcode_first_segment_timeout_seconds: float = 30.0
    transcode_segment_wait_timeout_seconds: float = 10.0
    transcode_audio_bitrate_kbps: int = 192
    # Slow iGPUs (for example Intel Gen9.5 on a Celeron) can take several
    # seconds to initialise the driver for the first time; deadlines tighter
    # than that are reported as inconclusive rather than unsupported.
    transcode_vainfo_timeout_seconds: float = 15.0
    transcode_test_encode_timeout_seconds: float = 15.0
    # Overall budget for one capability probe. Startup waits on it, so a wedged
    # driver must not hold the API hostage; the probe is flagged inconclusive
    # and retried in the background when the budget expires.
    transcode_capability_probe_timeout_seconds: float = 20.0
    # A timed-out hardware probe is inconclusive, not a verdict. Retry in the
    # background so a slow iGPU initialisation cannot demote the whole process
    # to software encoding until the next restart.
    transcode_capability_probe_retries: int = 3
    transcode_capability_probe_retry_delay_seconds: float = 5.0

    # Trickplay sprites. Opt-in: generation is lazy and bounded because it
    # spends CPU and cache disk on demand.
    trickplay_enabled: bool = False
    trickplay_interval_seconds: int = Field(default=10, ge=1, le=120)
    trickplay_max_frames: int = Field(default=100, ge=1, le=1000)
    trickplay_concurrency: int = Field(default=1, ge=1, le=4)
    trickplay_disk_budget_mb: int = Field(default=512, ge=16, le=8192)
    trickplay_frame_width: int = Field(default=320, ge=64, le=640)
    trickplay_frame_height: int = Field(default=180, ge=64, le=640)
    trickplay_columns: int = Field(default=10, ge=1, le=20)

    # Authentication. When secret_key is unset a random key is generated once
    # and persisted in data_dir with mode 0600.
    secret_key: str | None = None
    jwt_issuer: str = "hearth"
    jwt_audience: str = "hearth-api"
    # Tolerance, in seconds, for clock movement between issuing and verifying a
    # token. The ``iat`` claim is stored with second granularity, so an NTP step
    # of even a fraction of a second backwards can otherwise make a token that
    # was just issued look like it is from the future and reject every
    # outstanding session.
    jwt_leeway_seconds: int = 2
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    media_token_seconds: int = 6 * 60 * 60

    # Accounts
    max_enabled_users: int = 15
    password_min_length: int = 8

    # Login throttling
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 60
    trust_proxy_headers: bool = False

    # Jobs
    embed_worker: bool = False
    job_poll_interval: float = 1.0
    job_worker_concurrency: int = 4
    job_retry_base_seconds: float = 2.0
    job_retry_max_seconds: float = 300.0

    # Media probing
    ffprobe_binary: str = "ffprobe"
    ffprobe_timeout_seconds: float = 30.0
    ffprobe_concurrency: int = 4

    # Direct-play streaming
    stream_chunk_bytes: int = 512 * 1024

    # Subtitles
    subtitle_max_bytes: int = 4 * 1024 * 1024

    # Playback state
    watched_threshold: float = 0.90
    playback_session_gap_seconds: int = 300

    # API and Security Hardening
    cors_origins: list[str] = ["*"]
    max_request_body_bytes: int = 50 * 1024 * 1024

    # Scanning
    scan_mass_delete_threshold: float = 0.30
    scan_mass_delete_min_files: int = 10
    scan_missing_grace_hours: float = 24.0
    scan_interval_hours: float = 6.0
    scan_scheduler_enabled: bool = True
    scan_watch_enabled: bool = True
    scan_watch_debounce_seconds: float = 10.0
    scan_watch_refresh_seconds: float = 60.0
    scan_scheduler_wake_seconds: float = 30.0

    # Metadata providers (online API keys live in plugin configuration)
    tmdb_base_url: str = "https://api.themoviedb.org/3"
    tmdb_image_base_url: str = "https://image.tmdb.org/t/p"
    tmdb_timeout_seconds: float = 10.0
    tmdb_cache_ttl_hours: float = 168.0
    tmdb_min_interval_seconds: float = 0.05
    metadata_match_threshold: float = 0.80
    metadata_retry_base_hours: float = 6.0
    metadata_retry_max_hours: float = 72.0
    metadata_unmatched_retry_hours: float = 24.0

    # Music metadata
    # Where album genres come from: embedded file tags, the metadata provider,
    # or file tags with the provider as a fallback.
    music_genre_source: Literal["provider", "file", "prefer_file"] = "prefer_file"
    musicbrainz_base_url: str = "https://musicbrainz.org/ws/2"
    musicbrainz_timeout_seconds: float = 10.0
    musicbrainz_rate_limit_seconds: float = 1.0
    musicbrainz_user_agent: str = USER_AGENT
    musicbrainz_cache_ttl_hours: float = 168.0
    cover_art_archive_base_url: str = "https://coverartarchive.org"
    listenbrainz_enabled: bool = True
    listenbrainz_base_url: str = "https://api.listenbrainz.org"

    # Book metadata
    openlibrary_base_url: str = "https://openlibrary.org"
    openlibrary_covers_base_url: str = "https://covers.openlibrary.org"
    google_books_base_url: str = "https://www.googleapis.com/books/v1"

    # Images and comic pages
    image_cache_dir: Path = Path("/data/cache/images")
    comic_cache_dir: Path = Path("/data/cache/comics")
    image_download_timeout_seconds: float = 20.0
    image_max_download_bytes: int = 20 * 1024 * 1024
    image_variant_quality: int = 82
    image_blurhash_components: int = 4
    image_process_workers: int = 2
    image_allowed_hosts: list[str] = [
        "image.tmdb.org",
        "coverartarchive.org",
        "archive.org",
        "covers.openlibrary.org",
        "books.google.com",
    ]

    # Plugins
    plugins_dir: Path | None = None
    builtin_plugins_dir: Path | None = None

    @property
    def database_url(self) -> str:
        """SQLAlchemy async URL for the configured SQLite database."""
        return f"sqlite+aiosqlite:///{self.db_path}"

    @property
    def images_dir(self) -> Path:
        """Root directory for cached artwork originals and variants."""
        return self.image_cache_dir

    @property
    def comics_dir(self) -> Path:
        """Root directory for extracted and resized comic pages."""
        return self.comic_cache_dir

    @property
    def trickplay_root(self) -> Path:
        """Root directory for trickplay sprites."""
        return self.trickplay_dir

    @property
    def backups_dir(self) -> Path:
        """Default directory for generated backup archives."""
        return self.backup_dir

    @property
    def user_plugins_dir(self) -> Path:
        """Root directory for user-installed custom plugins."""
        return self.plugins_dir or (self.data_dir / "plugins")

    @property
    def core_plugins_dir(self) -> Path:
        """Root directory for built-in bundled plugins."""
        if self.builtin_plugins_dir is not None:
            return self.builtin_plugins_dir
        # In Docker container or when /app/plugins exists, use it
        container_candidate = Path("/app/plugins")
        if container_candidate.is_dir():
            return container_candidate
        # Fall back to "plugins" in current working directory / repo root
        return Path("plugins").resolve()


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
