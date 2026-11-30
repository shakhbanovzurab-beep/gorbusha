# Leo: Controlled Determinism (2026-11-30)

## Задача

Сохранить автономное планирование Leo и одновременно сделать условия хода
воспроизводимыми: одинаковые вход, состояние, конфигурация и внешние условия должны давать
одинаковую последовательность действий и одинаковый результат.

## Что было источником недетерминизма

1. **Модель.** `ChatRequest` уходил без `temperature` и `seed`; Studio хранил температуру
   пользователя, но агентский ход её не применял. Провайдер выбирал температуру сам.
2. **Промпт и инструменты не версионировались в ходе.** Не было видно, какой текст политики,
   какая схема инструментов и какой набор таблиц участвовали в конкретном ответе.
3. **Маршрутизация.** При нехватке места `turn.route` спрашивал внешнего судью, а `turn.effort`
   — второго; при таймауте брался порядок правила. Один и тот же вопрос мог получить разный
   порядок наборов из-за latency и ответа судьи.
4. **Случайные границы обёртки.** `secrets.token_bytes` давал новый маркер недоверенного текста
   на каждый прогон.
5. **Память и время.** Recall памяти имеет дедлайн; в контекст попадает минута текущего времени.
   Это состояние/внешние условия, но они не фиксировались в отчёте.
6. **Версии моделей и API** не попадали в запись прогона; при fallback было неясно, кто ответил.
7. **Повторы.** Идемпотентность действий уже была, но политика retry не была частью описания
   хода.

## Внедрённая модель

### 1. Версии и отпечатки

- `agent.domain.determinism` — единая точка версий:
  - `controlled-determinism@1`;
  - `leo-turn-workflow@1`;
  - `tool-registry@1`;
  - `leo-policy@2026-11-30` + SHA-256 текста политики.
- `TurnPayload.determinism` (`DeterminismTerms`) едет в задаче и содержит политику, workflow,
  версию промпта, версию инструментов, температуру, лимит токенов, seed и флаг controlled.
- `agent_runs.determinism` — JSONB-запись прогона: версии, модель, generation,
  `prompt_sha256`, `context_sha256`, `tools_sha256`, routing, memory, tool sequence, rounds,
  `answer_sha256`, outcome. Миграция `c1d2e3f4a5b6`.

### 2. Temperature = 0 и seed

- В controlled-режиме `DeterminismTerms.temperature = 0.0`; `ContextBuilder` передаёт её в
  `ChatRequest`.
- Seed стабилен: SHA-256 канонического JSON от вопроса, треда, пространства, языка, страницы,
  переключателей, маршрута и вложений; 31 бит.
- `ChatRequest.seed` уходит в OpenRouter (`chat_body`), как и `temperature`.
- Для голосовой сессии Gemini Live выставляется `temperature=0.0`.
- Studio-температура сохраняется в manifest как `requested_temperature`, но не применяется в
  controlled-режиме.

### 3. Планирование, декомпозиция, решения

Controlled-режим не заменяет модель жёстким сценарием: модель по-прежнему сама решает, какие
инструменты вызвать и как разложить задачу. Зафиксированы условия этого решения:

- порядок наборов — правило `rules_v2`, без внешнего router-судьи;
- порядок инструментов внутри набора — сортировка по имени;
- порядок выбранных инструментов — порядок вызовов модели, а не завершения параллельных
  корутин;
- workflow: `context → model → tools → model → approval → model → end`, лимиты
  `HARD_ROUNDS=10`, `CALLS_PER_ROUND=8`, условия завершения — answer, paused, round_limit,
  deadline, stopped, failed.

### 4. Состояние, контекст, память

- В manifest пишутся `context_sha256` (все сообщения, тексты, байты картинок и tool calls),
  `prompt_sha256` (system message), `tools_sha256` (имена, описания и JSON-схемы).
- Пишется `memory: {on, recalled}`.
- Время и страница остаются в volatile-сегменте; они входят в `context_sha256` и потому
  различают ходы, у которых различается состояние.
- Границы обёртки недоверенного текста остаются случайными по соображениям безопасности; они
  перечислены в `excluded_randomness` и не меняют инструкции модели.

### 5. Идемпотентность, retry, ошибки

- Сохранены существующие ключи: `agent.turn:<run>:<round>` для вызовов модели, `action:index`
  для действий, `Idempotency-Key` для хода.
- `retry` в manifest фиксирует политику: один retry модели до первого байта, затем следующая
  модель; поздний/неуверенный ответ судьи оставляет правило; типизированный отказ инструмента —
  ответ, неожиданный сбой не повторяется; задача очереди не ретраится.
- `api` в manifest фиксирует версии chat/decisions/tools.

### 6. Логирование

- `Leo: условия детерминированного хода` — policy, seed, temperature, prompt/tools hashes,
  routing.
- `Leo: раунд модели` — round, finish, tool names, temperature, seed.
- `Leo: выбран инструмент` — round, tool, effect, в порядке вызовов.
- `Leo: ход закончен` — status, outcome, rounds, tool sequence, answer hash.
- Существующие audit/action/step записи сохранены.

## Как проверить

```sql
SELECT determinism
FROM agent_runs
WHERE thread_id = '<thread>' AND user_id = '<user>'
ORDER BY started_at DESC
LIMIT 1;
```

Ожидаемые поля: `policy`, `workflow`, `prompt_version`, `prompt_sha256`, `tools_version`,
`tools_sha256`, `context_sha256`, `generation.temperature = 0.0`, `generation.seed`,
`routing`, `memory`, `tool_sequence`, `rounds`, `answer_sha256`, `outcome`.

## Тесты воспроизводимости

- `tests/features/agent/test_determinism.py` — 5 тестов:
  - controlled-ход получает temperature 0, стабильный seed и полный manifest;
  - два прогона с одинаковым сценарием дают одинаковые seed, tool sequence и answer hash;
  - одинаковые `PreparedContext` дают одинаковый `ChatRequest`, а seed не зависит от порядка
    ключей;
  - fingerprint реестра инструментов стабилен;
  - `chat_body` не добавляет temperature/seed, когда их нет.
- `tests/features/agent` (без eval) и `tests/core/ai` — проходят.
- `tests/features/catalog`, `tests/features/calendar`, `tests/features/files`,
  `tests/features/whiteboards` — проходят.
- Ruff и mypy по изменённым срезам — без ошибок.

## Ограничения

- Провайдер может не соблюдать `seed`; temperature 0 и seed — управляемые условия, а не
  гарантия идентичных байтов ответа. Это записано в `excluded_randomness`.
- Внешние данные (память, календарь, каталог) и время — часть состояния и входят в отпечатки;
  при их изменении ход не обязан совпадать.
- Голосовой звук и распознавание речи не воспроизводимы; фиксируются условия и инструменты
  голосового хода, а не аудио.
- `AGENT_CONTROLLED_DETERMINISM=false` возвращает studio-температуру и внешних судей
  маршрутизации/усилия; это оставлено для отладки и сравнительных прогонов.
