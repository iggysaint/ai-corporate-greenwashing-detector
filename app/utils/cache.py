"""Small bounded in-memory cache used by the analysis services."""

from collections import OrderedDict
from threading import RLock
from typing import Any, Generic, TypeVar

V = TypeVar("V")


class BoundedCache(OrderedDict, Generic[V]):
    """Least-recently-used dictionary with a hard size limit.

    The services cache parsed filings and results per process. On a public host an unbounded
    dictionary would let visitors grow memory without limit, so the oldest entry is dropped instead.
    """

    def __init__(self, maxsize: int = 64) -> None:
        super().__init__()
        if maxsize < 1:
            raise ValueError("maxsize must be at least 1")
        self.maxsize = maxsize
        self._lock = RLock()

    def __setitem__(self, key: str, value: V) -> None:
        with self._lock:
            super().__setitem__(key, value)
            self.move_to_end(key)
            while len(self) > self.maxsize:
                super().__delitem__(next(iter(self)))

    def __getitem__(self, key: str) -> V:
        with self._lock:
            value = super().__getitem__(key)
            self.move_to_end(key)
            return value

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self[key] if key in self else default
