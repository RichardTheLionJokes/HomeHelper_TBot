# AGENTS.md — HomeHelper · Telegram-бот

Точка входа в «память» проекта. OpenCode читает этот файл автоматически в начале
каждой сессии, а `docs/STATUS.md` и `docs/PLAN.md` подключены как `instructions`
в `opencode.jsonc` —所以他们 тоже сразу попадают в контекст.

## Что это за проект

Telegram-бот — **общий канал конфигурации HomeHelper**, а не только подсистемы
чеков. Первая подсистема — приём чеков: бот принимает фото бумажного чека или
слипа терминала, извлекает позиции «товар — стоимость» и после подтверждения
пользователем публикует JSON в RabbitMQ. Дальше сообщение забирает 1С
(PinkRabbitMQ — внешняя система, её код в этот репозиторий не входит): сохраняет
сырое тело в универсальный регистр-«входящие» `СообщенияRabbitMQ`, подтверждает
(ack) и позже разбирает регламентным заданием. Результат обработки 1С кладёт
в `homehelper.notify`, а Python-notifier пересылает уведомление в Telegram.
Непринятые сообщения паркуются в `homehelper.failed`.

Другие подсистемы HomeHelper добавляются как модули этого же бота, а не как
отдельные боты: у пользователя один чат, один профиль и один набор настроек.

Хост — Windows 11 + Docker Desktop. **Python на хосте не установлен и не
нужен**: запуск, тесты и утилиты — только через Docker Compose. Git-репозитория
пока нет (на 2026-11-18).

## Карта репозитория

| Путь | Что внутри |
|---|---|
| `docs/STATUS.md` | «Сейчас»: этап, фокус, блокеры, следующий шаг |
| `docs/PLAN.md` | План по этапам M0…M6 с чек-боксами и критериями готовности |
| `docs/DECISIONS.md` | Журнал решений: дата, решение, причина, последствия |
| `docs/JOURNAL.md` | Хронология работ, новые записи сверху |
| `README.md` | Пользовательская документация: запуск, провайдеры, очереди |
| `docs/1c.md`, `docs/1c_example.bsl` | Контракт и каркас модуля для 1С |
| `bot/` | Код бота: `handlers/`, `middlewares/`, `extractors/`, `queue/`, `db.py`, `notifier.py` |
| `tools/` | `extract.py`, `rmq_smoke.py`, `rmq_consume.py`, `rmq_topology.py` |
| `tests/` | pytest (60 тестов) |

## Железные правила

1. **Только Docker.** Любая Python-команда — `docker compose run --rm --no-deps bot python ...`.
   Не предлагать `pip install` на хосте и не искать локальный python/node.
2. **Топологию RabbitMQ объявляет только** `python -m tools.rmq_topology`.
   Бот, notifier и 1С очереди не создают (только пассивная проверка) — иначе
   `406 PRECONDITION_FAILED` при расхождении аргументов.
3. **Очереди фиксированы:** `homehelper.receipts.process` (входящая очередь источника
   `telegram`, бот → 1С), `homehelper.retry` (DLX + TTL 60 c → обратно в process),
   `homehelper.notify` (1С → notifier), `homehelper.failed` (парковка непринятых
   сообщений, без TTL и DLX). Имя входящей очереди хранится в справочнике
   `ИсточникиДанныхRabbitMQ.ОчередьВходящих`; retry/failed/notify — общие
   константы модуля 1С, не реквизиты источника.
   Новую очередь добавлять только с записью в `docs/DECISIONS.md`.
4. **Демо-провайдер — только для UX.** В рабочем `.env` `EXTRACTOR_CHAIN=qr`
   или `qr,vlm`; `demo` не должен молча подставлять фиктивные чеки в прод-поток.
5. **Контракт с 1С** (`bot/models.py::build_payload` + `docs/1c.md`) меняется
   синхронно: код, документация, каркас модуля 1С. Обязательные ключи:
   `receipt_uuid`, `items[].name/qty/price/sum`; в AMQP — `message_id`,
   `type=receipt`, `app_id=homehelper-bot`.
6. **1С подтверждает (ack) только после записи в регистр.** Повторная доставка
   защищается ключом `(Источник, IDСообщения)`; при окончательной неудаче —
   сначала publish в `homehelper.failed`, потом уведомление, только потом ack.
7. **Секреты только в `.env`.** Новая переменная → обновить `.env.example` и README.
8. **После изменений кода — тесты:** `docker compose run --rm --no-deps bot python -m pytest -q`.
9. **Бот приватный.** В рабочем `.env` заполнен `ALLOWED_USER_IDS` (свой
   `user_id` и те, кого пускаем). Пустое значение — пускать всех — только для
   отладки, при старте пишется `WARNING`. Список проверяют и `bot`, и
   `notifier` (получатель из `homehelper.notify`). Новый участник: правка
   `.env` + `docker compose up -d`.

## Команды

```powershell
docker compose up -d --build                                        # запуск
docker compose run --rm --no-deps bot python -m pytest -q           # тесты
docker compose run --rm --no-deps bot python -m tools.check         # связь с Telegram, токен, белый список
docker compose run --rm --no-deps bot python -m tools.rmq_topology  # создать очереди (один раз)
docker compose run --rm --no-deps bot python -m tools.rmq_topology --status
docker compose run --rm --no-deps bot python -m tools.extract фото.jpg --chain demo
docker compose run --rm --no-deps -e RABBITMQ_ENABLED=true bot python -m tools.rmq_smoke
docker compose run --rm --no-deps bot python -m tools.rmq_consume
```

## Ритуал ведения памяти (обязателен)

В начале сессии этот файл, `docs/STATUS.md` и `docs/PLAN.md` уже в контексте.

Перед завершением любой значимой задачи или сессии:

1. `docs/JOURNAL.md` — добавить запись **сверху**: дата, что сделано, чем
   проверено, что осталось.
2. `docs/STATUS.md` — переписать «Сейчас», «Блокеры», «Следующий шаг» так,
   чтобы они отражали реальность на эту минуту.
3. `docs/PLAN.md` — отметить выполненные пункты (`[x]`) и статусы этапов.
4. `docs/DECISIONS.md` — если решение меняет архитектуру, контракт или процесс,
   добавить новую запись. Старые записи не редактируются и не удаляются.

Правила ведения:

- даты в ISO: `2026-11-18`;
- статусы: ✅ готово, 🚧 в работе, ⬜ не начато, ⛔ блокер, 💤 отложено;
- в `STATUS.md` — только «сейчас», история живёт в `JOURNAL.md`;
- если факт изменился — исправить `STATUS.md`/`PLAN.md`, а не копить противоречия.

## Окружение и грабли

- PowerShell 5.1 ломает JSON в `opencode api`: писать `\"` и `\u0020` вместо
  пробелов в путях.
- `docker compose run --rm --no-deps bot ...` не поднимает RabbitMQ: для работы
  с очередями брокер должен быть запущен.
- Исходники `bot/`, `tools/`, `tests/` смонтированы в контейнер; `watchfiles`
  перезапускает бота при сохранении.
- Данные — в томах `homehelper_bot_data` (SQLite `/data/bot.db`) и
  `homehelper_rabbitmq_data`.
- Провайдер VLM — любой OpenAI-совместимый; OpenRouter не используем (в РФ нужен
  постоянный VPN).
- Токена proverkacheka пока нет; QR всё равно детектится и пишется в лог.

## Чего в проекте нет (чтобы не искать зря)

- Кода 1С здесь нет — только `docs/1c.md` и `docs/1c_example.bsl`.
- Нет git-истории, CI, деплой-скриптов и миграций БД (схема создаётся при старте).
