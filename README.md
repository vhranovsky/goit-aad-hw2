# ReAct-агент для Game Analytics & LiveOps

## 1. Опис проєкту
Автономний ReAct-агент на базі **LangGraph** для аналізу ключових метрик мобільних ігор: когортного утримання, юніт-економіки UA-кампаній, воронки рівнів та рекламної монетизації. Агент використовує цикл `agent → tools → agent → formatter`, Pydantic v2 валідацію інструментів, структурований вивід (`V_AgentFinalResponse`) та багаторівневий захист (`max_steps`, `timeout`, `LoopDetector`).

## 2. Доменна задача
- **Домен:** Game Analytics / Mobile LiveOps.
- **Що вирішує агент:** відповідає на аналітичні запити продакт-менеджера або UA-менеджера, комбінуючи дані з кількох джерел.
- **Інструменти (tools):**
  - `get_cohort_retention` — повертає D1/D3/D7 retention та installs за грою, країною і платформою.
  - `calculate_unit_economics` — обчислює ROAS D7, прогнозований LTV, маржу та вердикт (SCALE / OPTIMIZE / STOP).
  - `analyze_level_funnel` — аналізує win-rate та churn-rate по рівнях для пошуку bottleneck-рівнів.
  - `check_ad_monetization` — повертає eCPM, Impressions/DAU та ARPDAU за форматом реклами.

## 3. Архітектура
- **LLM-провайдер:** Google Gemini (`gemini-2.5-flash`) або локальна Ollama (`qwen3:8b`) — перемикається через `LLM_PROVIDER`.
- **Граф (LangGraph `StateGraph`):** `START → agent → (conditional: tools | formatter) → END`, із циклом `tools → agent`.
- **Захисні механізми:** `max_steps = 10`, `timeout = 90 сек` (`time.monotonic()`), `LoopDetector` (`max_repeats = 3`).
- **Логування:** `V_Logger` записує кожен крок у `log.json`.

## 4. Інструкція запуску
1. Створити віртуальне середовище та встановити залежності:
   ```bash
   pip install -r requirements.txt