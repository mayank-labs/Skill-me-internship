from collections import OrderedDict
from threading import Lock


class LRUCache:
    def __init__(self, max_size=128):
        if max_size < 1:
            raise ValueError("max_size must be positive")
        self._max_size = max_size
        self._entries = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._lock = Lock()

    def get_or_load(self, key, load):
        with self._lock:
            if key in self._entries:
                self._hits += 1
                self._entries.move_to_end(key)
            else:
                self._misses += 1
                self._entries[key] = load(key)
                if len(self._entries) > self._max_size:
                    self._entries.popitem(last=False)
            return self._entries[key]

    def clear(self):
        with self._lock:
            self._entries.clear()

    def __len__(self):
        with self._lock:
            return len(self._entries)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"hits": self._hits, "misses": self._misses}
