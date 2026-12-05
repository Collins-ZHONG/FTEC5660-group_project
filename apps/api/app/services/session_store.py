"""Short-lived, process-local storage for student documents."""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from ..student_schemas import StudentDocument


class SessionNotFound(LookupError):
    """The supplied session ID is unknown or has expired."""


class SessionConflict(RuntimeError):
    """The session changed during a long-running operation."""


@dataclass
class _SessionEntry:
    document: StudentDocument
    expires_at: float
    revision: int = 0


class StudentSessionStore:
    """An in-memory idle-expiring store intended for the single-process local prototype."""

    def __init__(
        self,
        ttl_seconds: int = 30 * 60,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds < 1:
            raise ValueError("Session TTL must be positive")
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._sessions: dict[str, _SessionEntry] = {}
        self._lock = threading.RLock()

    def create(self, document: StudentDocument) -> str:
        with self._lock:
            self._remove_expired(self._clock())
            session_id = secrets.token_urlsafe(32)
            self._sessions[session_id] = _SessionEntry(
                document=document.model_copy(deep=True),
                expires_at=self._clock() + self.ttl_seconds,
            )
            return session_id

    def read(self, session_id: str) -> StudentDocument:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                raise SessionNotFound
            now = self._clock()
            if entry.expires_at <= now:
                del self._sessions[session_id]
                raise SessionNotFound
            entry.expires_at = now + self.ttl_seconds
            return entry.document.model_copy(deep=True)

    def snapshot(self, session_id: str) -> tuple[StudentDocument, int]:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                raise SessionNotFound
            now = self._clock()
            if entry.expires_at <= now:
                del self._sessions[session_id]
                raise SessionNotFound
            entry.expires_at = now + self.ttl_seconds
            return entry.document.model_copy(deep=True), entry.revision

    def check_revision(self, session_id: str, expected_revision: int) -> None:
        """Reject a match result if its student document changed or expired during scoring."""
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                raise SessionNotFound
            now = self._clock()
            if entry.expires_at <= now:
                del self._sessions[session_id]
                raise SessionNotFound
            if entry.revision != expected_revision:
                raise SessionConflict
            entry.expires_at = now + self.ttl_seconds

    def replace(
        self,
        session_id: str,
        expected_revision: int,
        document: StudentDocument,
    ) -> StudentDocument:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                raise SessionNotFound
            now = self._clock()
            if entry.expires_at <= now:
                del self._sessions[session_id]
                raise SessionNotFound
            if entry.revision != expected_revision:
                raise SessionConflict
            entry.document = document.model_copy(deep=True)
            entry.revision += 1
            entry.expires_at = now + self.ttl_seconds
            return entry.document.model_copy(deep=True)

    def update(
        self,
        session_id: str,
        updater: Callable[[StudentDocument], StudentDocument],
    ) -> StudentDocument:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                raise SessionNotFound
            now = self._clock()
            if entry.expires_at <= now:
                del self._sessions[session_id]
                raise SessionNotFound
            updated = updater(entry.document.model_copy(deep=True))
            if not isinstance(updated, StudentDocument):
                raise TypeError("Session updates must return a StudentDocument")
            entry.document = updated.model_copy(deep=True)
            entry.revision += 1
            entry.expires_at = now + self.ttl_seconds
            return entry.document.model_copy(deep=True)

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()

    def expire(self) -> int:
        with self._lock:
            before = len(self._sessions)
            self._remove_expired(self._clock())
            return before - len(self._sessions)

    def _remove_expired(self, now: float) -> None:
        expired = [
            session_id
            for session_id, entry in self._sessions.items()
            if entry.expires_at <= now
        ]
        for session_id in expired:
            del self._sessions[session_id]
