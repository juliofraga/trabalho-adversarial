from __future__ import annotations

import time
from collections.abc import Callable

class RequestPacer:
    def __init__(
        self,
        interval_seconds: float,
        *,
        clock: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        if interval_seconds < 0:
            raise ValueError("interval_seconds não pode ser negativo")
        
        self.interval_seconds = interval_seconds
        self._clock = clock or time.monotonic
        self._sleep = sleeper or time.sleep
        self._last: float | None = None

    def wait_turn(self) -> float:
        """Aguarda o intervalo mínimo entre chamadas e retorna o tempo de espera em segundos"""
        
        if self._last is None:
            self._last = self._clock()
            return 0.0
        
        delay = max(0.0, self.interval_seconds - (self._clock() - self._last))
        
        if delay:
            self._sleep(delay)
        
        self._last = self._clock()
        
        return delay
