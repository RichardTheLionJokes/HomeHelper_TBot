# План работ

Статусы: ✅ готово · 🚧 в работе · ⬜ не начато · ⛔ блокер · 💤 отложено.

## M0 · Каркас бота — ✅

- [x] aiogram 3, FSM, SQLite (`users`, `receipts`)
- [x] приём фото, подготовка изображения (EXIF, ресайз), детект QR
- [x] таблица «товар — стоимость», кнопки «Всё верно» / «Исправить» / «Отмена»
- [x] ручная правка строк «название; цена»
- [x] команды `/start`, `/help`, `/cancel`, `/settings`
- [x] меню команд в Telegram (`set_my_commands`) и постоянные кнопки в чате
- [x] хранение настроек пользователя в SQLite

## M1 · Распознавание — ✅

- [x] `qr`: pyzbar → OpenCV, запрос в proverkacheka, разбор ответа ОФД
- [x] `vlm`: любой OpenAI-совместимый `/chat/completions` с картинкой
- [x] `demo`: фиктивный чек для проверки UX без токенов
- [x] цепочка провайдеров, реестр, таймауты, `VLM_JSON_MODE`, `VLM_PROXY`
- [x] тесты разбора, цепочки, изображений, QR

## M2 · Docker и запуск — ✅

- [x] multi-stage `Dockerfile` (targets `dev` / `prod`)
- [x] compose: `bot`, `notifier`, `rabbitmq`, профиль `ollama`
- [x] монтирование исходников + `watchfiles` (автоперезапуск)
- [x] общий образ `homehelper-bot:latest` для bot и notifier
- [x] переименование проекта `checks → receipts` (compose project, образ, тома)
- [x] переименование проекта `receipts → t_bot`, образ `homehelper-bot`, compose `homehelper`

## M3 · RabbitMQ — ✅

- [x] `bot/queue/topology.py` — единственное описание очередей
- [x] `tools/rmq_topology` (`--status`, `--recreate`, `--purge`)
- [x] `Publisher`: confirms, `mandatory`, passive check, переподключение
- [x] DLX → `homehelper.retry` (TTL 60 c) → `homehelper.receipts.process`, счётчик `x-death`
- [x] `tools/rmq_smoke`, `tools/rmq_consume` (`--action ack|reject`)
- [x] `bot/notifier.py` + сервис `notifier` (`homehelper.notify` → Telegram)
- [x] проверено на живом брокере: publish, reject → retry → повторная доставка

## M4 · Интеграция с 1С — 🚧

- [x] `docs/1c.md`: универсальный регистр `СообщенияRabbitMQ`, справочник источников, перечисление статусов
- [x] идентификатор сообщения: `MessageId` → `CorrelationId` → SHA-256, ключ `(Источник, IDСообщения)`
- [x] `docs/1c_example.bsl`: каркас с исходами `Записано`/`Дубль`/`Повторить`/`Карантин`
- [x] очередь `homehelper.failed` и порядок «парковка → уведомление → ack»
- [x] два лимита: доставка по `x-death`/`x-retry-count` (12) и обработка по счётчику (3)
- [x] notifier: контракт `source` + `recipient`, совместимость с `user_id`
- [x] входящая очередь — реквизит справочника `ОчередьВходящих`; обход всех источников
- [x] `BasicReject`: диагностика `ПроверитьBasicReject()` и fallback `Отклонить()`
- [x] очереди переименованы в `homehelper.*`; старые `receipts.*` чистит `--recreate`
- [x] `/settings` и документация не затронуты; 47 тестов проходят
- [ ] создать в 1С справочник, перечисление и регистр
- [ ] приём сообщений из `homehelper.receipts.process` в 1С (PinkRabbitMQ)
- [ ] запись сырого JSON в регистр + `ack` после записи
- [ ] проверить `BasicReject` на живом брокере; при `requeue=true` включить `BasicRejectДелаетRequeue()`
- [ ] регламентное задание разбора, `Обработано`/`Ошибка`, уведомление в `homehelper.notify`
- [ ] сквозной тест: фото в Telegram → строка в регистре 1С → ответ пользователю

## M5 · Боевой запуск — ⬜

- [ ] `.env`: `TELEGRAM_BOT_TOKEN`, `PROVERKACHEKA_TOKEN`, `RABBITMQ_ENABLED=true`
- [ ] `api.telegram.org` доступен из контейнера (VPN или `TELEGRAM_PROXY`), `tools.check` зелёный
- [x] белый список `ALLOWED_USER_IDS` — бот и notifier отвечают только своим
- [ ] выбран и проверен VLM-провайдер на реальных слипах
- [ ] `EXTRACTOR_CHAIN` без `demo`
- [ ] определено место постоянной работы (ПК / сервер / машина 1С) и автозапуск
- [ ] бэкап томов `homehelper_bot_data` и `homehelper_rabbitmq_data`
- [ ] понятная процедура обновления и откат
- [ ] логи и мониторинг (хотя бы `docker compose logs` + healthcheck RabbitMQ)

## M6 · После MVP — 💤

- [ ] кэш разбора по `sha256` фото (не платить за повторную отправку)
- [ ] статусы чеков в боте и `/status` («в очереди», «передан в 1С», «ошибка»)
- [ ] сравнение качества провайдеров на реальных чеках (данные уже в `payload`)
- [ ] отчёт «траты за период» в боте
- [ ] экспорт чеков из 1С обратно в бота (поиск/повтор)
