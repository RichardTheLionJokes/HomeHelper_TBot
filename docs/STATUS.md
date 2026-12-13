# Статус проекта

Обновлено: **2026-11-23**

## Этап

**M4 — интеграция с 1С** (🚧). Этапы M0–M3 (бот, распознавание, Docker,
RabbitMQ) готовы.

## Сейчас

Согласован и описан универсальный приёмник сообщений: регистр
`СообщенияRabbitMQ`, справочник `ИсточникиДанныхRabbitMQ`, перечисление
`СтатусыСообщений`, очередь карантина `homehelper.failed`. Входящая очередь
источника хранится в справочнике (`ОчередьВходящих`), сервисные очереди
retry/failed/notify — константы модуля. Контракт уведомлений расширен до
`source` + `recipient`. Для `BasicReject` добавлены диагностика и fallback через
ручную публикацию в `homehelper.retry`. Очереди переименованы в namespace
`homehelper.*`, старые `receipts.*` удаляются через `rmq_topology --recreate`.
Проект переименован в `t_bot`, compose-проект — `homehelper`, образ —
`homehelper-bot`; бот описан как общий канал конфигурации, чеки — первая
подсистема. Документация и каркас 1С переписаны, Python-часть (notifier,
publisher, топология) обновлена и проверена тестами. Добавлен белый список
`ALLOWED_USER_IDS`: бот отвечает только своим, посторонние молча игнорируются;
`notifier` проверяет `recipient` по тому же списку. Выяснено, почему бот молчал
на `/start`: маршрутизация исправна, но с этой сети недоступен
`api.telegram.org:443` (Bot API блокируется отдельно от мессенджера). Добавлены
`TELEGRAM_PROXY`, проверка `tools.check` и диагностика в логах.
Дальше — поднять бота через VPN/прокси и создать объекты в 1С.

## Что уже работает

- Интерфейс: меню команд «☰» и постоянные кнопки «📷 Прислать чек»,
  «⚙️ Настройки», «❓ Помощь»; `/start` показывает приветствие и кнопки, при
  старте в лог пишется `https://t.me/<username>`.
- Бот: фото → QR/VLM/demo → таблица «товар — стоимость» → подтверждение или
  ручная правка → SQLite.
- Цепочка провайдеров `qr → vlm → demo`, порядок задаётся `EXTRACTOR_CHAIN` и
  командой `/settings`.
- Четыре очереди: `homehelper.receipts.process`, `homehelper.retry` (TTL 60 c, `x-death`),
  `homehelper.failed` (парковка без TTL/DLX), `homehelper.notify`; топология
  создаётся только `tools.rmq_topology`.
- Publisher confirms + `mandatory=True` + пассивная проверка очереди;
  `message_id = receipt_uuid`, `type=receipt`, `app_id=homehelper-bot`.
- `notifier` отдельным контейнером: `source`/`recipient`, совместимость с
  `user_id`, предупреждение и ack для неподдерживаемых источников; чужой
  `recipient` не в `ALLOWED_USER_IDS` — не отправляется, ack + лог.
- Универсальный контракт 1С: `docs/1c.md`, каркас `docs/1c_example.bsl`
  (исходы `Записано`/`Дубль`/`Повторить`/`Карантин`, два лимита попыток,
  парковка, зависшие строки; входящая очередь — из
  `ИсточникиДанныхRabbitMQ.ОчередьВходящих`).
- `BasicReject`: `ПроверитьBasicReject()` для диагностики и `Отклонить()` с
  fallback на публикацию в `homehelper.retry` + `x-retry-count`.
- Бот приватный: `ALLOWED_USER_IDS` в `.env`, `WhitelistMiddleware` на
  `update`-middleware, посторонние игнорируются молча; `notifier` проверяет
  `recipient` по тому же списку.
- Сеть до Telegram: `TELEGRAM_PROXY` для бота и `notifier` (http/socks5),
  прокси на хосте — `host.docker.internal`; при старте печатается ссылка
  `t.me/<username>`, отказ белого списка логируется с `user_id`.
- `tools.check` — проверка токена, связи с Bot API, белого списка и провайдеров
  без поллинга; коды выхода 2/3/4.
- `qr`: успех определяется по `data.json` (`code: 1`), суммы из копеек
  переводятся в рубли.
- 60 pytest-тестов проходят в контейнере.

## Блокеры

| Что | Почему | Что нужно |
|---|---|---|
| Объекты 1С | справочник, перечисление и регистр ещё не созданы | создать по `docs/1c.md`, подключить каркас модуля |
| Реальные чеки | нет `PROVERKACHEKA_TOKEN` | токен с proverkacheka.com |
| Слипы терминала | не выбран VLM-провайдер | `VLM_BASE_URL`, `VLM_MODEL`, `VLM_API_KEY` |
| Bot API | с этой сети `api.telegram.org:443` не отвечает (мессенджер работает) | включить VPN или задать `TELEGRAM_PROXY`; проверить `python -m tools.check` |
| `BasicReject` | не проверено в PinkRabbitMQ | вызвать `ПроверитьBasicReject("homehelper.receipts.process")` и посмотреть `rabbitmqctl list_queues`; при `requeue=true` включить fallback |

## Следующий шаг

0. Вернуть в `.env` `TELEGRAM_BOT_TOKEN` и `ALLOWED_USER_IDS`, обеспечить доступ
   к `api.telegram.org` (VPN или `TELEGRAM_PROXY`), выполнить
   `docker compose up -d --build`, затем
   `docker compose run --rm --no-deps bot python -m tools.check` — ждём
   `✅ Связь есть` и ссылку `t.me/<username>`.
1. Создать в 1С: справочник `ИсточникиДанныхRabbitMQ` (элемент `telegram`,
   `Включён = Истина`, `ОчередьВходящих = homehelper.receipts.process`), перечисление
   `СтатусыСообщений`, регистр `СообщенияRabbitMQ`; загрузить макет PinkRabbitMQ
   и модуль из `docs/1c_example.bsl`.
2. Заполнить `.env`: `TELEGRAM_BOT_TOKEN`, `ALLOWED_USER_IDS` (свой `user_id`),
   `TELEGRAM_PROXY` при блокировке Bot API, `PROVERKACHEKA_TOKEN`,
   `RABBITMQ_ENABLED=true`, при необходимости `VLM_*`.
3. `docker compose up -d`, затем `python -m tools.rmq_topology` и `--status`
   (должно быть четыре очереди). Если в брокере остались старые `receipts.*`,
   один раз выполнить `--recreate`.
4. Прогнать `tools.rmq_smoke` и проверить сценарии: дубль по `MessageId`,
   reject → retry → process, не-JSON → `homehelper.failed`, уведомление.
5. Проверить `BasicReject`: одно тестовое сообщение →
   `ПроверитьBasicReject("homehelper.receipts.process")` → `rabbitmqctl list_queues`.
   Если `requeue=true`, поставить `BasicRejectДелаетRequeue()` в `Истина`.
6. Сквозной тест: фото в Telegram → строка в регистре 1С → уведомление.

## Открытые вопросы

- Где будет постоянно работать бот: этот ПК, отдельный сервер или машина с 1С?
- Нужен ли пользователю статус чека в боте (`/status`) до/после интеграции с 1С?
- Какой VLM-провайдер доступен без VPN и укладывается в бюджет?
