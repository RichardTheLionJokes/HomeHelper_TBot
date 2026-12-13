# Журнал работ

Новые записи сверху. Даты — ISO. Записи не редактируются и не удаляются;
если решение изменилось, добавляется новая запись.

## 2026-11-23 — QR-чеки: `code: 1` — это успех, суммы приходят в копейках

**Проблема**

- На любой чек с QR бот отвечал «Не удалось распознать чек: qr: проверка
  чека: код 1», хотя сайт proverkacheka те же фото разбирал.

**Причина**

- `bot/extractors/qr.py::parse_check_response` считал успехом только
  `code: 0`, а рабочий API отвечает `code: 1`, когда чек найден.
- Суммы `price` / `sum` / `totalSum` API отдаёт в копейках целыми числами,
  а парсер подставлял их как рубли (чек на 362,90 ₽ показался бы на 36 290 ₽).
- Сверено с рабочими реализациями API: `receipt-tracker` (`code != 1` →
  ошибка, деление на 100) и C# `ReceiptSaver` (int-поля с комментарием
  «сумма в коп.»).

**Сделано**

- Успех определяется наличием `data.json`, а не конкретным кодом; текст
  ошибки берётся из `data`/`message`, 401 по-прежнему подсказывает про
  `PROVERKACHEKA_TOKEN`.
- `_kopecks()`: `8990 → 89.90`, итог чека тоже из копеек.
- `tests/test_qr.py` переписан под реальный ответ: `code: 1`, копейки,
  `json` строкой, ошибка с сообщением, 401, пустой список позиций.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 60 passed.
- Живой чек не прогонялся: в сессии нет токена (D-021).

**Осталось**

- Проверить в Telegram на реальном чеке: должна появиться таблица с суммами
  в рублях. Если ошибка повторится — в логе есть `proverkacheka: ...`
  (DEBUG) с сырым ответом.

## 2026-11-23 — Почему `/start` молчал: Bot API недоступен, `TELEGRAM_PROXY` и `tools.check`

**Диагноз**

- Маршрутизация проверена офлайн: апдейт `/start` через `Dispatcher.feed_update`
  даёт приветствие с клавиатурой разрешённому `user_id` и тишину чужому —
  хендлеры и белый список исправны.
- SQLite в томе пуст: `users` 0, `receipts` 0 — до хендлеров не дошёл ни один
  апдейт (ни фото, ни сохранённая настройка).
- `tools.check` с фиктивным токеном: `TelegramNetworkError … Cannot connect to
  host api.telegram.org:443 [149.154.166.110]`. С хоста
  `Test-NetConnection api.telegram.org -Port 443` — тоже `False`, HTTPS-запрос
  по таймауту. Мессенджер при этом работает: Bot API блокируется отдельно
  от MTProto. Поэтому бот молча ретраил поллинг.

**Сделано**

- `bot/telegram.py`: `make_bot()` — единая точка создания `Bot` с прокси.
- `bot/config.py`: `telegram_proxy`, пусто — прямое подключение.
- `bot/__main__.py` и `bot/notifier.py`: используют `make_bot`; при старте
  `get_me` пишет `https://t.me/<username>`, при сетевой ошибке — `ERROR` с
  подсказкой про VPN/`TELEGRAM_PROXY` и `tools.check`; предупреждение, если в
  `ALLOWED_USER_IDS` попал id самого бота.
- `bot/middlewares/whitelist.py`: отказ теперь `WARNING` с `user_id` и
  username — по логу сразу видно, кого добавить в список.
- `tools/check.py`: проверка токена, `getMe`, белого списка и провайдеров без
  поллинга; коды выхода 2/3/4 (нет токена / неверный токен / нет связи).
- `requirements.txt`: `aiohttp-socks` для `socks5://`; `docker-compose.yml`:
  `extra_hosts: host.docker.internal:host-gateway`.
- `.env.example`, `README.md` («Если бот молчит»), `docs/DECISIONS.md` D-022.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 59 passed.
- `tools.check` без токена — код 2; с фиктивным — код 4 и понятное сообщение.
- Тест поймал `getattr`-ошибку в логе белого списка — исправлено.

**Осталось**

- Включить VPN или задать `TELEGRAM_PROXY`, вернуть токен и `ALLOWED_USER_IDS`,
  выполнить `docker compose up -d --build`, затем
  `python -m tools.check` — ждём `✅ Связь есть` и ссылку `t.me/...`.
- Проверить в Telegram: `/start` → кнопки, фото → таблица.

## 2026-11-23 — Видимый интерфейс: меню команд и кнопки в чате

**Сделано**

- `bot/keyboards.py`: `main_kb()` — постоянная клавиатура «📷 Прислать чек»,
  «⚙️ Настройки», «❓ Помощь»; подписи вынесены в константы `BTN_*`, чтобы
  хендлеры и клавиатура не разъезжались.
- `bot/handlers/common.py`: `/start` показывает приветствие вместе с меню;
  кнопка «Прислать чек» объясняет, как сфотографировать чек; «Помощь» и
  `/help` — один хендлер; ответ на любой текст напоминает про фото.
- `bot/handlers/settings.py`: кнопка «Настройки» открывает то же, что
  `/settings`.
- `bot/__main__.py`: `set_my_commands()` — команды видны в меню «☰»; при старте
  в лог печатается `https://t.me/<username>`, чтобы было понятно, какого бота
  открывать. Обе операции необязательны: сбой сети не мешает поллингу.
- `README.md`: раздел «Интерфейс» — кнопки, команды, что делать, если бот молчит.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 59 passed.
- Импорт `bot.__main__`, состав `COMMANDS`, кнопок и число хендлеров.

**Осталось**

- Вернуть `TELEGRAM_BOT_TOKEN` и `ALLOWED_USER_IDS` в `.env`, выполнить
  `docker compose up -d` — сейчас контейнера `bot` нет, поэтому в Telegram
  никто не отвечает (см. D-021).
- Проверить в Telegram: `/start` → кнопки, фото → таблица, «Исправить» →
  ручной ввод, `/cancel`.

## 2026-11-22 — `notifier` проверяет `recipient`; зафиксирован ритуал работы с агентом

**Сделано**

- `bot/notifier.py`: `handle_message(..., allowed)` — если `ALLOWED_USER_IDS`
  задан, уведомление на чужой `recipient` не отправляется: notifier пишет
  предупреждение в лог и подтверждает сообщение. Пустой список — прежнее
  поведение (любой получатель), при старте `WARNING`.
- `tests/test_notifier.py`: 3 теста — отправка разрешённому, отказ чужому,
  работа без списка.
- `docs/1c.md`: для 1С зафиксировано, что `recipient` должен совпадать с
  разрешённым `user_id`.
- `docs/DECISIONS.md`: D-021 — работа с агентом через `docker compose down`
  и пустой `.env`.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 59 passed.

**Осталось**

- Задать `ALLOWED_USER_IDS` в рабочем `.env` и пересоздать контейнеры.
- Проверить уведомление из `homehelper.notify` на свой `recipient`.

## 2026-11-21 — Белый список `ALLOWED_USER_IDS`: бот только для своих

**Сделано**

- `bot/config.py`: поле `allowed_user_ids`, функция `parse_user_ids()` и
  свойство `allowed_user_id_set` — разбор «123, 456», мусор пропускается
  с предупреждением в лог.
- `bot/middlewares/whitelist.py`: `WhitelistMiddleware` пропускает только
  разрешённые `user_id`, остальных молча игнорирует (ни ответа, ни записи в БД).
  Берёт `event_from_user`, при его отсутствии достаёт автора из обновления.
- `bot/__main__.py`: middleware на `dispatcher.update.outer_middleware`, при
  старте список печатается в лог, пустой список — `WARNING`.
- `.env.example` и `README.md`: переменная и раздел «Доступ: только свои».
- `tests/test_whitelist.py`: 9 тестов на разбор строки и на middleware.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 56 passed.
- `event_from_user` доступен на `update`-middleware: `UserContextMiddleware`
  регистрируется в `Dispatcher.__init__` (aiogram 3.31.0).

**Осталось**

- Задать `ALLOWED_USER_IDS` в рабочем `.env` и пересоздать контейнер.
- Проверить в Telegram: свой ID проходит, второй аккаунт молчит.
- Решить, нужен ли белый список для `notifier` (адресат из `homehelper.notify`).

## 2026-11-20 — Проект переименован в `t_bot`, бот стал общим для конфигурации

**Сделано**

- Compose-проект `homehelper-receipts` → `homehelper`; образ
  `homehelper-receipts-bot:latest` → `homehelper-bot:latest`; тома явно названы
  `homehelper_bot_data`, `homehelper_rabbitmq_data`, `homehelper_ollama_data`.
- AMQP `app_id` изменён на `homehelper-bot`.
- `AGENTS.md` и `README.md` описывают бота как общий канал конфигурации;
  приём чеков — первая подсистема, новые подсистемы добавляются модулями.
- Обновлены `docs/1c.md`, `docs/PLAN.md`, `docs/STATUS.md`, путь в
  `Путь к папке в Ubuntu.txt`; добавлено D-019.
- Папку проекта пользователь переименовывает `t_bot_receipts` → `t_bot`
  самостоятельно.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 47 passed.

**Осталось**

- Переименовать папку, при необходимости перенести сессию OpenCode.
- Удалить старые контейнеры, образ и тома `homehelper-receipts*` (данные
  решено не переносить), затем `docker compose up -d --build` и
  `rmq_topology`.

## 2026-11-20 — Очереди переименованы в `homehelper.*`

**Сделано**

- Все очереди получили namespace `homehelper.`:
  `homehelper.receipts.process` (входящая Telegram), `homehelper.retry`,
  `homehelper.failed`, `homehelper.notify`. Старые имена `receipts.*` больше
  не используются.
- `bot/queue/topology.py`: новые константы и `LEGACY_QUEUES`; `tools/rmq_topology
  --recreate` удаляет и старые `receipts.*`, чтобы не оставалось двух наборов.
- `bot/config.py`: `rabbitmq_queue` по умолчанию `homehelper.receipts.process`.
- Обновлены `README.md`, `AGENTS.md`, `docs/1c.md` (включая раздел перехода),
  `docs/1c_example.bsl`, `docs/PLAN.md`, `docs/STATUS.md`; добавлено D-018.
- В `docs/STATUS.md` блокеры и следующий шаг используют новые имена.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 47 passed.

**Осталось**

- Один раз выполнить `rmq_topology --recreate` на живом брокере (удалит
  старые очереди вместе с тестовыми сообщениями), обновить
  `ОчередьВходящих` в справочнике 1С.

## 2026-11-19 — Очередь источника из справочника, диагностика `BasicReject`

**Сделано**

- Справочник `ИсточникиДанныхRabbitMQ`: реквизит `Очередь` заменён на
  `ОчередьВходящих` — только входящая очередь источника (для Telegram —
  `receipts.process`); retry/failed/notify остаются общими константами модуля.
- `docs/1c_example.bsl`: добавлены `ОчередьИсточника()`,
  `ПринятьСообщенияИзВсехИсточников()` (обход элементов с `Включён = Истина`),
  проверка пустого `ОчередьВходящих`; `ПринятьСообщенияИзОчереди()` принимает
  `МаксСообщений`.
- `BasicReject` в PinkRabbitMQ принимает только тег, поэтому добавлены
  `BasicRejectДелаетRequeue()`, `Отклонить()` (BasicReject или публикация
  в `receipts.retry` + ack) и `ПроверитьBasicReject()` для диагностики.
  При ручной перепубликации счётчик ведётся в `x-retry-count`;
  `КоличествоПопытокДоставки()` читает его первым.
- `docs/1c.md`: раздел про `requeue`, порядок диагностики, таблица «что видно
  в `list_queues` → вывод», чек-лист и частые проблемы обновлены.
- `README.md`, `AGENTS.md`, `docs/DECISIONS.md` (D-016, D-017).

**Проверено**

- Правки только в документации и каркасе 1С; Python-код не менялся.
- `docker compose run --rm --no-deps bot python -m pytest -q` — 46 passed.

**Осталось**

- Создать объекты 1С и проверить `BasicReject` на живом PinkRabbitMQ
  (`ПроверитьBasicReject("receipts.process")` + `rabbitmqctl list_queues`).

## 2026-11-19 — Универсальный приёмник в 1С, карантин, новый контракт notify

**Сделано**

- Переработан контракт 1С: регистр `СообщенияRabbitMQ` с измерениями
  `Источник` + `IDСообщения`, справочник `ИсточникиДанныхRabbitMQ`,
  перечисление `СтатусыСообщений` (`Новый`, `ВРаботе`, `Обработано`, `Ошибка`).
- `IDСообщения`: `MessageId` → `CorrelationId` → SHA-256 тела; лимит 255
  символов; источник задаёт потребитель, а не тело сообщения.
- В топологию добавлена очередь `receipts.failed` (без TTL и DLX). Приём
  возвращает исход `Записано`/`Дубль`/`Повторить`/`Карантин`; порядок при
  окончательной неудаче — парковка → уведомление → ack.
- Разделены лимиты: `МаксПопытокДоставки()` = 12 по `x-death`,
  `МаксПопытокОбработки()` = 3 по счётчику регистра; добавлен повторный захват
  строк, зависших в `ВРаботе`, через 900 секунд.
- `bot/notifier.py`: поддержка `source`/`recipient` и `message_id`,
  совместимость с `user_id`/`chat_id`; уведомления с чужим `source`
  подтверждаются с предупреждением в лог.
- `bot/queue/publisher.py`: AMQP-свойство `type=receipt`.
- Полностью переписаны `docs/1c.md` и `docs/1c_example.bsl`; обновлены
  `README.md`, `AGENTS.md`, `docs/DECISIONS.md` (D-013…D-015), `docs/PLAN.md`,
  `docs/STATUS.md`.

**Проверено**

- `docker compose run --rm --no-deps bot python -m pytest -q` — 46 тестов
  проходят (было 40; добавлены проверки карантина, `source`/`recipient`,
  `message_id`).

**Осталось**

- Создать объекты в 1С и подключить каркас модуля.
- Проверить `BasicReject` → DLX на живом PinkRabbitMQ.
- Прогнать сценарии дубля, retry и парковки; сквозной тест с Telegram.

## 2026-11-18 — RabbitMQ, notifier, документация 1С, переименование

**Сделано**

- Добавлен `bot/queue/topology.py` — единственное описание очередей и аргументов.
- `tools/rmq_topology.py`: `--status`, `--recreate`, `--purge`; фильтр
  добавленного брокером `x-queue-type: classic`.
- `Publisher`: пассивная проверка очереди, `mandatory=True`, publisher
  confirms, переподключение при ошибке.
- `bot/notifier.py` + сервис `notifier`: `receipts.notify` → Telegram,
  без поллинга; ack на `forbidden` / `bad request`.
- `tools/rmq_consume.py` (`--action ack|reject`) для ручной проверки очередей.
- `docs/1c.md`, `docs/1c_example.bsl`: PinkRabbitMQ, регистр-«входящие», ack
  после записи, `x-death`, уведомления, оговорка про `BasicReject`.
- Проект переименован `t_bot_checks → t_bot_receipts`: compose project
  `homehelper-receipts`, образ `homehelper-receipts-bot:latest`.
- README и `.env.example` актуализированы.

**Проверено**

- Топология создаётся на живом брокере; `--status` показывает очереди.
- Smoke publish → consume → ack.
- Reject → `receipts.retry` → возврат в `receipts.process` через 60 c,
  `x-death` с `reason=rejected`, `count=1`.
- Очереди после тестов очищены; 40 pytest-тестов проходят.

**Прочее**

- Проект OpenCode привязан к новой папке: запись `t_bot_checks` удалена из
  `opencode.db`, сессии переехали в проект `t_bot_receipts`.
- Добавлены файлы памяти проекта: `AGENTS.md`, `docs/STATUS.md`,
  `docs/PLAN.md`, `docs/DECISIONS.md`, `docs/JOURNAL.md`, `opencode.jsonc`.

**Осталось**

- Реальные токены (`TELEGRAM_BOT_TOKEN`, `PROVERKACHEKA_TOKEN`) и боевой запуск.
- Модуль 1С и проверка `BasicReject`.

## 2026-11-13 — Каркас проекта

**Сделано**

- Бот на aiogram 3: приём фото, подготовка изображения, детект QR.
- Провайдеры `qr`, `vlm`, `demo` и цепочка с переключением через `EXTRACTOR_CHAIN`.
- SQLite-схема `users` / `receipts`, настройки пользователя, `/settings`.
- Docker: multi-stage `Dockerfile`, compose с `bot`, `rabbitmq`, профиль `ollama`.
- Базовые тесты распознавания, форматирования и изображений.

**Проверено**

- Запуск в Docker, ручная проверка сценария на демо-чеке.
- `pytest` в контейнере.
