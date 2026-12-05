# Завдання 3: Захисні механізми агента - max_steps, timeout та детекція зациклення.

import hashlib
import json
import time
from dataclasses import dataclass

# Конфігурація лімітів безпеки агента.
@dataclass
class V_SafetyConfig:
    """Конфігурація лімітів безпеки агента."""
    max_steps: int = 10
    timeout_seconds: float = 90.0
    max_loop_repeats: int = 3


# Детекція зациклення: виявляє N однакових викликів tool + args поспіль.
class V_LoopDetector:
    def __init__(self, max_repeats: int = 3):
        self.max_repeats = max_repeats
        self.recent_calls: list[str] = []

    def reset(self) -> None:
        self.recent_calls.clear()

    # Повертає True, якщо виявлено зациклення.
    def check(self, tool_name: str, args: dict) -> bool:
        serialized = json.dumps(args, sort_keys=True, ensure_ascii=False)
        call_hash = hashlib.md5(f"{tool_name}:{serialized}".encode("utf-8")).hexdigest()
        self.recent_calls.append(call_hash)

        if len(self.recent_calls) >= self.max_repeats:
            last_n = self.recent_calls[-self.max_repeats:]
            if len(set(last_n)) == 1:
                return True
        return False


# Виконання агента: перевірка тайм-ауту та ліміту кроків.
class V_ExecutionGuard:
    def __init__(self, config: V_SafetyConfig):
        self.config = config
        self.start_time = time.monotonic()
        self.loop_detector = V_LoopDetector(max_repeats=config.max_loop_repeats)

    def reset(self) -> None:
        self.start_time = time.monotonic()
        self.loop_detector.reset()

    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.start_time

    def is_timeout(self) -> bool:
        return self.elapsed_seconds() >= self.config.timeout_seconds

    def is_max_steps(self, step_count: int) -> bool:
        return step_count >= self.config.max_steps