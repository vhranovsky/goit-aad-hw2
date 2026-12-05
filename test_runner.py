# Завдання 3 та 4: Демонстрація захисних механізмів, прогін 4 тест-кейсів
# різної складності та збереження trajectory.json і test_results.json.

import json
import time

from agent import create_react_agent, run_query
from logger import V_Logger
from safety import V_LoopDetector, V_SafetyConfig
from tools import run_unit_tests


TEST_CASES = [
    {
        "id": "TC-001",
        "query": "Який retention (D1, D3, D7) у гри marble_out на iOS в США?",
        "expected": "Точні показники D1=46.0%, D3=27.3%, D7=17.2% та installs=9800.",
        "complexity": "simple",
    },
    {
        "id": "TC-002",
        "query": "Порівняй retention marble_out на Android у США та Бразилії. Де утримання вище?",
        "expected": "Два виклики get_cohort_retention (US та BR) і порівняння D1/D3/D7.",
        "complexity": "medium",
    },
    {
        "id": "TC-003",
        "query": (
            "Проведи аудит гри marble_out: знайди найпроблемніший рівень у діапазоні 1-10, "
            "перевір rewarded-рекламу та порахуй юніт-економіку при CPI=$1.80 і ARPU D7=$0.95."
        ),
        "expected": "Виклик 3 різних tools (funnel, ad_monetization, unit_economics) та зведений висновок.",
        "complexity": "complex",
    },
    {
        "id": "TC-004",
        "query": "Порахуй юніт-економіку для кампанії з CPI=$2.50 і ARPU D7=$0.60. Чи варто масштабувати?",
        "expected": "Виклик calculate_unit_economics, вердикт STOP (збиткова).",
        "complexity": "simple",
    },
]

# Демонстрація спрацювання V_LoopDetector, max_steps та timeout (Завдання 3).
def demo_safety_mechanisms() -> None:
    print("=== Демонстрація захисних механізмів ===")

    # 1. V_LoopDetector
    detector = V_LoopDetector(max_repeats=3)
    for i in range(1, 4):
        is_loop = detector.check("get_cohort_retention", {"game_id": "marble_out", "country": "US"})
        print(f"  V_LoopDetector виклик #{i}: loop={is_loop}")
    assert is_loop is True

    # 2. max_steps = 1 (штучне обмеження для демонстрації)
    app_steps, guard_steps, _ = create_react_agent(V_SafetyConfig(max_steps=1, timeout_seconds=60))
    res_steps = run_query(app_steps, guard_steps, TEST_CASES[2]["query"])
    print(f"  max_steps demo -> stop_reason={res_steps.get('stop_reason')}, steps={res_steps.get('step_count')}")

    # 3. timeout = 0.001с (штучне обмеження для демонстрації)
    app_to, guard_to, _ = create_react_agent(V_SafetyConfig(max_steps=10, timeout_seconds=0.001))
    time.sleep(0.01)
    res_to = run_query(app_to, guard_to, TEST_CASES[0]["query"])
    print(f"  timeout demo -> stop_reason={res_to.get('stop_reason')}")
    print("=== Захисні механізми перевірено ===\n")


# Запуск основного набору тест-кейсів та збереження JSON-артефактів.
def run_test_suite() -> None:
    logger = V_Logger()
    app, guard, _ = create_react_agent(
        safety_config=V_SafetyConfig(max_steps=10, timeout_seconds=90.0, max_loop_repeats=3),
        logger=logger,
    )

    results = []
    for tc in TEST_CASES:
        print(f"Running {tc['id']} ({tc['complexity']}): {tc['query'][:65]}...")
        t0 = time.monotonic()

        try:
            res = run_query(app, guard, tc["query"])
            structured = res.get("structured_response") or {}
            actual = structured.get("answer") or str(res["messages"][-1].content)
            steps = res.get("step_count", 0)
            stop_reason = res.get("stop_reason")
            status = "partial" if stop_reason else "success"

            tool_calls = [
                call.get("name", "unknown")
                for msg in res.get("messages", [])
                if hasattr(msg, "tool_calls") and msg.tool_calls
                for call in msg.tool_calls
            ]
        except Exception as e:
            actual = f"Error: {e}"
            structured = {}
            steps = -1
            stop_reason = "exception"
            status = "error"
            tool_calls = []

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        results.append({
            "test_id": tc["id"],
            "query": tc["query"],
            "expected": tc["expected"],
            "actual": actual[:500],
            "structured_output": structured,
            "status": status,
            "stop_reason": stop_reason,
            "steps": steps,
            "tool_calls": tool_calls,
            "elapsed_ms": elapsed_ms,
            "complexity": tc["complexity"],
        })
        print(f"  -> {status} | steps={steps} | tools={tool_calls} | {elapsed_ms}ms")

    # Збереження результатів
    file_results = "test_results.json"
    logger.save("trajectory.json")
    with open(file_results, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"[Runner] Результати збережено у {file_results} ({len(results)} тест-кейсів)")


if __name__ == "__main__":
    run_unit_tests()
    demo_safety_mechanisms()
    run_test_suite()