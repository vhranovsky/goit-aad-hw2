# Завдання 3: Структуроване JSON-логування траєкторії виконання агента.

import json
import time
from datetime import datetime, timezone
from typing import Any

# Логує кожен крок графа (agent / tools / formatter) для post-mortem аналізу.
class V_Logger:
    def __init__(self):
        self.steps: list[dict[str, Any]] = []
        self.start_time = time.monotonic()

    def reset(self) -> None:
        self.steps.clear()
        self.start_time = time.monotonic()

    def log_step(
        self,
        step_num: int,
        node: str,
        input_data: str,
        output_data: str,
        tool_calls: list[dict[str, Any]] | None = None,
        duration_ms: int = 0,
    ) -> None:
        self.steps.append({
            "step_number": step_num,
            "node_name": node,
            "input": str(input_data)[:500],
            "output": str(output_data)[:500],
            "tool_calls": tool_calls or [],
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "duration_ms": duration_ms,
            "elapsed_ms": int((time.monotonic() - self.start_time) * 1000),
        })

    def save(self, filepath: str = "log.json") -> None:
        payload = {
            "total_steps": len(self.steps),
            "total_time_ms": int((time.monotonic() - self.start_time) * 1000),
            "trajectory": self.steps,
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"[Logger] Лог збережено у {filepath} ({len(self.steps)} записів)")