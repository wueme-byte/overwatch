"""Значение, которое держим в памяти процесса какое-то время (список коллекций, цвета фонов…)."""
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class Kept:
    ttl: float                   # сколько секунд значение считается свежим
    value: Any = None            # None — ещё ни разу не брали
    at: float = 0.0              # когда взяли

    def fresh(self) -> bool:
        return self.value is not None and time.time() - self.at < self.ttl

    def put(self, value: Any) -> Any:
        self.value, self.at = value, time.time()
        return value
