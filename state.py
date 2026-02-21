"""Thread-safe in-memory state store for analysis sessions."""
import threading


class StateStore:
    def __init__(self):
        self._data: dict = {}
        self._lock = threading.Lock()

    def _key(self, user_id: str, channel_id: str) -> str:
        return f"{user_id}:{channel_id}"

    def set(self, user_id: str, channel_id: str, value: dict) -> None:
        with self._lock:
            self._data[self._key(user_id, channel_id)] = value

    def get(self, user_id: str, channel_id: str) -> dict | None:
        with self._lock:
            return self._data.get(self._key(user_id, channel_id))

    def update(self, user_id: str, channel_id: str, **kwargs) -> None:
        with self._lock:
            key = self._key(user_id, channel_id)
            if key in self._data:
                self._data[key].update(kwargs)

    def delete(self, user_id: str, channel_id: str) -> None:
        with self._lock:
            self._data.pop(self._key(user_id, channel_id), None)


state_store = StateStore()
