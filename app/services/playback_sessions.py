"""In-memory active playback session registry for the admin Now Playing view."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal

from app.db.base import utcnow

if TYPE_CHECKING:
    from app.services.transcode.session import SessionManager, TranscodeSession

SESSION_IDLE_TIMEOUT_SECONDS = 95

PlaybackSessionState = Literal["playing", "paused"]
PlayMethod = Literal["direct_play", "remux", "transcode"]


@dataclass(slots=True)
class ActivePlaybackSession:
    """One active client playback session tracked in memory."""

    session_key: str
    user_id: str
    username: str
    item_id: str
    library_id: str
    item_type: str
    title: str
    subtitle: str | None
    image_id: str | None
    position_ms: int
    duration_ms: int | None
    state: PlaybackSessionState
    play_method: PlayMethod
    device_id: str
    device_name: str
    client_name: str
    started_at: datetime
    last_activity_at: datetime


@dataclass(slots=True)
class EnrichedPlaybackSession:
    """Active playback session joined with live transcode metrics when available."""

    session_key: str
    user_id: str
    username: str
    item_id: str
    library_id: str
    item_type: str
    title: str
    subtitle: str | None
    image_id: str | None
    position_ms: int
    duration_ms: int | None
    state: PlaybackSessionState
    play_method: PlayMethod
    device_id: str
    device_name: str
    client_name: str
    started_at: datetime
    last_activity_at: datetime
    transcode_session_id: str | None = None
    transcode_mode: str | None = None
    is_hardware: bool = False
    fps: float | None = None
    speed: str | None = None


def parse_user_agent(user_agent: str | None) -> tuple[str, str]:
    """Derive a concise ``(client_name, device_name)`` pair from a User-Agent."""
    if not user_agent or not user_agent.strip():
        return ("Web Client", "Unknown Device")

    ua = user_agent.strip()
    lower = ua.lower()

    if "hearth-android" in lower or "okhttp" in lower:
        client = "Hearth Android"
    elif "edg/" in lower:
        client = "Edge"
    elif "firefox/" in lower:
        client = "Firefox"
    elif "chrome/" in lower or "crios/" in lower:
        client = "Chrome"
    elif "safari/" in lower:
        client = "Safari"
    else:
        client = ua.split("/", 1)[0][:40] or "Web Client"

    if "android" in lower:
        device = "Android"
    elif "iphone" in lower:
        device = "iPhone"
    elif "ipad" in lower:
        device = "iPad"
    elif "macintosh" in lower or "mac os x" in lower:
        device = "macOS"
    elif "windows" in lower:
        device = "Windows"
    elif "linux" in lower:
        device = "Linux"
    else:
        device = "Browser"

    return (client, device)


def build_session_key(user_id: str, item_id: str, device_id: str) -> str:
    """Return a deterministic key for a user + item + device playback session."""
    return f"{user_id}:{item_id}:{device_id}"


def _derive_play_method(
    transcode: TranscodeSession | None,
    requested: PlayMethod | None = None,
) -> PlayMethod:
    if transcode is not None:
        if transcode.plan.mode in {"remux", "direct_stream"}:
            return "remux"
        return "transcode"
    return requested or "direct_play"


def enrich_session(
    session: ActivePlaybackSession,
    transcode: TranscodeSession | None = None,
) -> EnrichedPlaybackSession:
    """Attach live transcode metrics to an active playback session."""
    play_method = _derive_play_method(transcode, session.play_method)
    return EnrichedPlaybackSession(
        session_key=session.session_key,
        user_id=session.user_id,
        username=session.username,
        item_id=session.item_id,
        library_id=session.library_id,
        item_type=session.item_type,
        title=session.title,
        subtitle=session.subtitle,
        image_id=session.image_id,
        position_ms=session.position_ms,
        duration_ms=session.duration_ms,
        state=session.state,
        play_method=play_method,
        device_id=session.device_id,
        device_name=session.device_name,
        client_name=session.client_name,
        started_at=session.started_at,
        last_activity_at=session.last_activity_at,
        transcode_session_id=transcode.id if transcode is not None else None,
        transcode_mode=transcode.plan.mode if transcode is not None else None,
        is_hardware=transcode.is_hardware if transcode is not None else False,
        fps=transcode.fps if transcode is not None else None,
        speed=transcode.speed if transcode is not None else None,
    )


class PlaybackSessionRegistry:
    """Tracks currently active playback sessions in memory with idle expiry."""

    def __init__(self, idle_timeout_seconds: int = SESSION_IDLE_TIMEOUT_SECONDS) -> None:
        self._sessions: dict[str, ActivePlaybackSession] = {}
        self._idle_timeout = timedelta(seconds=idle_timeout_seconds)

    def prune_expired(self, *, now: datetime | None = None) -> int:
        """Remove sessions that have not reported activity within the TTL."""
        current = now or utcnow()
        cutoff = current - self._idle_timeout
        expired = [key for key, s in self._sessions.items() if s.last_activity_at < cutoff]
        for key in expired:
            self._sessions.pop(key, None)
        return len(expired)

    def upsert(
        self,
        *,
        user_id: str,
        username: str,
        item_id: str,
        library_id: str,
        item_type: str,
        title: str,
        subtitle: str | None,
        image_id: str | None,
        position_ms: int,
        duration_ms: int | None,
        state: PlaybackSessionState,
        device_id: str,
        device_name: str,
        client_name: str,
        play_method: PlayMethod = "direct_play",
        now: datetime | None = None,
    ) -> ActivePlaybackSession:
        """Insert or update an active playback session."""
        current = now or utcnow()
        self.prune_expired(now=current)
        key = build_session_key(user_id, item_id, device_id)
        existing = self._sessions.get(key)
        started_at = existing.started_at if existing is not None else current
        session = ActivePlaybackSession(
            session_key=key,
            user_id=user_id,
            username=username,
            item_id=item_id,
            library_id=library_id,
            item_type=item_type,
            title=title,
            subtitle=subtitle,
            image_id=image_id,
            position_ms=position_ms,
            duration_ms=duration_ms,
            state=state,
            play_method=play_method,
            device_id=device_id,
            device_name=device_name,
            client_name=client_name,
            started_at=started_at,
            last_activity_at=current,
        )
        self._sessions[key] = session
        return session

    def remove(self, user_id: str, item_id: str, device_id: str) -> ActivePlaybackSession | None:
        """Remove a playback session when the client reports ``stopped``."""
        key = build_session_key(user_id, item_id, device_id)
        return self._sessions.pop(key, None)

    def list_active(
        self,
        transcode_manager: SessionManager | None = None,
        *,
        now: datetime | None = None,
    ) -> list[EnrichedPlaybackSession]:
        """Return active sessions ordered by most recent activity, joined with transcodes."""
        self.prune_expired(now=now)
        transcodes_by_pair: dict[tuple[str, str], TranscodeSession] = {}
        if transcode_manager is not None:
            for ts in transcode_manager.list_sessions():
                transcodes_by_pair[(ts.user_id, ts.item_id)] = ts

        sessions = sorted(
            self._sessions.values(),
            key=lambda s: s.last_activity_at,
            reverse=True,
        )
        return [enrich_session(s, transcodes_by_pair.get((s.user_id, s.item_id))) for s in sessions]

    def clear(self) -> None:
        """Clear all tracked sessions (primarily for tests)."""
        self._sessions.clear()


_registry: PlaybackSessionRegistry | None = None


def get_playback_session_registry() -> PlaybackSessionRegistry:
    """Return the process-wide playback session registry."""
    global _registry
    if _registry is None:
        _registry = PlaybackSessionRegistry()
    return _registry


def reset_playback_session_registry() -> None:
    """Reset the global playback session registry (used in test fixtures)."""
    global _registry
    if _registry is not None:
        _registry.clear()
    _registry = None
