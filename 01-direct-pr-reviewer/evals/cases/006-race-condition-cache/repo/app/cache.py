import threading


class Cache:
    def __init__(self):
        self._items = {}
        self._lock = threading.Lock()
        self._hits = 0

    def get(self, key):
        value = self._items.get(key)
        if value is not None:
            self._hits += 1
        return value
