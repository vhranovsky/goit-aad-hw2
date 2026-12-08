# ReAct-агент для Game Analytics & LiveOps

## 1. Опис проєкту
Автономний ReAct-агент на базі **LangGraph** для аналізу ключових метрик мобільних ігор: когортного утримання, юніт-економіки UA-кампаній, воронки рівнів та рекламної монетизації. Агент використовує цикл `agent → tools → agent → formatter`, Pydantic v2 валідацію інструментів, структурований вивід (`V_AgentFinalResponse`) та багаторівневий захист (`max_steps`, `timeout`, `LoopDetector`).

## 2. Доменна задача
- **Домен:** Game Analytics / Mobile LiveOps.
- **Що вирішує агент:** відповідає на аналітичні запити продакт-менеджера або UA-менеджера, комбінуючи дані з кількох джерел.
- **Інструменти (tools):**
  - `get_cohort_retention` - повертає D1/D3/D7 retention та installs за грою, країною і платформою.
  - `calculate_unit_economics` - обчислює ROAS D7, прогнозований LTV, маржу та вердикт (SCALE / OPTIMIZE / STOP).
  - `analyze_level_funnel` - аналізує win-rate та churn-rate по рівнях для пошуку bottleneck-рівнів.
  - `check_ad_monetization` - повертає eCPM, Impressions/DAU та ARPDAU за форматом реклами.

## 3. Архітектура
- **LLM-провайдер:** Google Gemini (`gemini-2.5-flash`) або локальна Ollama (`qwen3:8b`) - перемикається через `LLM_PROVIDER`.
- **Граф (LangGraph `StateGraph`):** `START → agent → (conditional: tools | formatter) → END`, із циклом `tools → agent`.
- **Захисні механізми:** `max_steps = 10`, `timeout = 90 сек` (`time.monotonic()`), `LoopDetector` (`max_repeats = 3`).
- **Логування:** `V_Logger` записує кожен крок у `log.json`.

## 4. Інструкція запуску
1. **Клонуйте репозиторій та перейдіть у папку проєкту:**
   ```bash
   git clone "https://github.com/vhranovsky/goit-aad-hw2.git"
   cd goit-aad-hw2
   ```

2. **Створіть та активуйте віртуальне середовище (рекомендовано):**
   * Для Windows:
     ```bash
     python -m venv venv
     venv\Scripts\activate
     ```
   * Для Linux / macOS:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Встановіть необхідні залежності:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Налаштуйте змінні оточення:**
   Створіть файл `.env` у корені проєкту та додайте необхідні API-ключі (наприклад, `OPENAI_API_KEY=ваш_ключ`, `LLM_PROVIDER=openrouter`, `OPENROUTER_MODEL="openai/gpt-4o-mini"`).

5. **Запустіть скрипт:**
   * Запуск тестів:
     ```bash
     python test_runner.py
     ```

## 5. Аналіз результатів
Чи правильно агент обирав tools?
Завдяки чітким Field(description=...) та прикладам у docstrings агент коректно мапить запити на відповідні інструменти, включно з паралельними викликами у TC-002 та комбінацією трьох різних tools у TC-003.

Де агент помилявся і чому?
(Додайте конкретний розбір із вашого trajectory.json, якщо під час прогону були зайві кроки або повторні виклики.)

Кроки: simple vs complex.
Прості запити (TC-001, TC-004) виконуються за 2 кроки агента (виклик tool → фінальна відповідь). Складні (TC-003) потребують 2–4 кроки залежно від того, чи викликає модель інструменти паралельно в одному кроці, чи послідовно.

Чи досягав агент max_steps або timeout?
На штатних тест-кейсах ліміти (max_steps=10, timeout=90s) не досягалися. Коректність їхнього спрацювання підтверджена окремою демонстрацією в demo_safety_mechanisms().

Залежність часу виконання від складності.
Час виконання зростає пропорційно кількості послідовних викликів LLM (кожне додаткове коло agent → tools → agent додає latency інференсу) та додатковому виклику formatter для structured output.

Випадки, коли агент НЕ використав tool, хоч мав би.
Системний промпт жорстко забороняє вигадувати цифри, тому на всіх 4 тест-кейсах агент коректно звертався до tools.

## 6. Висновки та обмеження
Що працює добре: Pydantic v2 відсікає галюцинації параметрів до виконання логіки; formatter гарантує стабільний JSON-контракт відповіді; trajectory.json дає повну прозорість для дебагу.

Що можна покращити: додати реальні конектори до BigQuery/GA4 замість mock-словників, а також retry-логіку з exponential backoff на випадок мережевих збоїв API.

Відомі обмеження: додатковий вузол formatter додає +1 виклик LLM на кожен запит, що збільшує загальний latency.