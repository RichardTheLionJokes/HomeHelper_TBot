# HomeHelper · Telegram-бот

Бот — общий Telegram-канал конфигурации HomeHelper. Первая подсистема — чеки:
бот принимает фото чека или слипа оплаты, вытаскивает список «товар —
стоимость», даёт проверить/поправить и отправляет результат в RabbitMQ. Дальше
чек забирает 1С (PinkRabbitMQ) и пишет в свой регистр; уведомления пользователю
возвращаются через отдельную очередь и Python-notifier. Другие подсистемы
добавляются как модули этого же бота, а не как отдельные боты.

Python на компьютере не нужен: всё запускается в Docker.

## Быстрый старт

```powershell
Copy-Item .env.example .env
# вставьте TELEGRAM_BOT_TOKEN от @BotFather
# и ALLOWED_USER_IDS — свой user_id от @userinfobot
docker compose up --build
# один раз создайте очереди RabbitMQ
docker compose run --rm --no-deps bot python -m tools.rmq_topology
```

Откройте бота в Telegram (ссылку `https://t.me/<username>` бот печатает в лог
при старте), нажмите **«Запустить»** — придёт приветствие и появится меню
кнопок. Дальше просто отправьте фото чека. По умолчанию цепочка `qr,demo`: если
QR-код не распознан с уверенностью ОФД (токена пока нет), сработает демо-режим и
вы увидите фиктивный чек с пометкой «ДЕМО-ДАННЫЕ» — так можно проверить весь UX
и очередь без внешних сервисов.

## Интерфейс

После `/start` внизу чата закрепляются кнопки, а в меню «☰» появляются команды:

| Кнопка / команда | Что делает |
|---|---|
| **📷 Прислать чек** | подсказывает, как сфотографировать чек (фото нужно отправлять обычным вложением) |
| **⚙️ Настройки** (`/settings`) | выбрать способ распознавания: QR, нейросеть, демо |
| **❓ Помощь** (`/help`) | пошаговая инструкция |
| `/start` | приветствие и меню кнопок |
| `/cancel` | отменить ручной ввод позиций |

У чека после распознавания появляются кнопки **«✅ Всё верно»**,
**«✏️ Исправить»** и **«❌ Отмена»**. «Исправить» ждёт позиции по одной в строке
в формате `название; цена`, `/cancel` выходит из этого режима.

Если бот молчит на любое сообщение — см. раздел «Если бот молчит» ниже.

## Если бот молчит

1. `docker compose ps` — сервис `bot` должен быть `Up`. Если `Exited` или его
   нет, смотрите логи: `docker compose logs --tail 100 bot`.
2. Что искать в логах:
   - `Нет связи с api.telegram.org ...` — сеть не пускает к Bot API, см. ниже;
   - `Доступ отклонён: user_id=...` — добавьте этот id в `ALLOWED_USER_IDS`
     и выполните `docker compose up -d`;
   - строка `Белый список: ...` при старте показывает, кого бот пускает;
   - `Откройте https://t.me/<username>` — ссылка на нужного бота.
3. Проверка окружения без запуска поллинга:
   ```powershell
   docker compose run --rm --no-deps bot python -m tools.check
   ```
   Печатает `@username` и ссылку, белый список, доступность провайдеров.
   Код выхода: `2` — токен не задан, `3` — токен неверный, `4` — нет связи.

**Bot API блокируется отдельно от Telegram.** Мессенджер ходит по MTProto и может
работать, а `api.telegram.org` (обычный HTTPS) — нет; тогда бот молча ретраит
подключение. Проверьте с хоста:

```powershell
Test-NetConnection api.telegram.org -Port 443
```

Если `TcpTestSucceeded = False`, включите системный VPN или задайте прокси
в `.env`:

```dotenv
TELEGRAM_PROXY=http://host.docker.internal:8080
# или
TELEGRAM_PROXY=socks5://host.docker.internal:1080
```

Прокси на хосте из контейнера доступен как `host.docker.internal`. После правки
`.env` выполните `docker compose up -d --build` — для `socks5` в образе нужен
пакет `aiohttp-socks`. Прокси применяется и к боту, и к `notifier`.


Остановить: `Ctrl+C`, затем `docker compose down`. Данные (SQLite и RabbitMQ)
живут в томах `homehelper_bot_data` и `homehelper_rabbitmq_data`.

## Доступ: только свои

Бот личный — владелец и, возможно, пара друзей. За это отвечает
`ALLOWED_USER_IDS`, список Telegram `user_id` через запятую:

```dotenv
ALLOWED_USER_IDS=123456789,987654321
```

Свой ID показывает `@userinfobot`. Посторонние **молча игнорируются**: бот не
отвечает, в SQLite ничего не пишет, в лог уходит одна строка `Доступ отклонён`.
Отвечать «доступ запрещён» не нужно — это лишь подтверждает, что бот жив.

Пустое значение = пускать всех; при старте в лог пишется `WARNING`. Так удобно
для отладки, но в рабочем `.env` список должен быть заполнен.

Переменная читается при создании контейнера: после правки `.env` выполните
`docker compose up -d`, чтобы бот пересоздался.

Белый список не защищает от кражи токена — тогда атакующий сам является ботом.
Он закрывает только посторонних, которые нашли бота по username.

Тот же список проверяет `notifier`: если в `homehelper.notify` придёт
уведомление на чужой `recipient`, оно не отправится — сообщение будет
подтверждено, а в лог уйдёт предупреждение.

## Как это работает

```
Telegram-фото
   → подготовка (EXIF-поворот, ресайз до 1800 px, детект QR-кода)
   → цепочка провайдеров: qr → vlm → demo (первый успешный побеждает)
   → таблица «товар — стоимость» + кнопки подтверждения
   → [✅ Всё верно] → SQLite + публикация в RabbitMQ (publisher confirms)
   → [✏️ Исправить] → ручной ввод строк «название; цена»
```

| Провайдер | Что делает | Что нужно |
|---|---|---|
| `qr` | читает QR чека и запрашивает данные в ОФД через proverkacheka.com | `PROVERKACHEKA_TOKEN` |
| `vlm` | отправляет фото vision-модели по OpenAI-совместимому API | `VLM_BASE_URL`, `VLM_MODEL`, `VLM_API_KEY` |
| `demo` | фиктивный чек для проверки сценария | ничего |

Порядок задаётся `EXTRACTOR_CHAIN`, а пользователь может переопределить его
командой `/settings`.

## Нейросеть: любой OpenAI-совместимый сервис

Отдельный код под каждого провайдера не нужен — достаточно указать `base_url`,
ключ и модель. Подойдёт любой сервис с эндпоинтом `/chat/completions`, который
умеет принимать картинки:

| Сервис | VLM_BASE_URL | Пример модели |
|---|---|---|
| OpenRouter | `https://openrouter.ai/api/v1` | `google/gemma-3-27b-it:free` |
| Groq | `https://api.groq.com/openai/v1` | vision-модель из их каталога |
| Mistral | `https://api.mistral.ai/v1` | `pixtral-12b-2409` |
| Together | `https://api.together.xyz/v1` | vision-модель из каталога |
| Ollama (локально) | `http://ollama:11434/v1` | `qwen2.5vl:7b` |

Локальный вариант:

```powershell
docker compose --profile ollama up -d
docker compose exec ollama ollama pull qwen2.5vl:7b
# в .env: VLM_BASE_URL=http://ollama:11434/v1, VLM_MODEL=qwen2.5vl:7b, VLM_API_KEY=
docker compose restart bot
```

Если провайдер не поддерживает `response_format=json_object`, поставьте
`VLM_JSON_MODE=false` — бот всё равно вытащит JSON из ответа.
Для запрещённых из РФ сервисов (например, Google AI Studio напрямую) есть
`VLM_PROXY` — прокси применяется только к запросам к модели.

## QR-код и proverkacheka

1. Зарегистрируйтесь на proverkacheka.com и возьмите токен в профиле.
2. `PROVERKACHEKA_TOKEN=...` в `.env`.
3. `EXTRACTOR_CHAIN=qr,vlm` — QR первым, нейросеть как фолбэк для слипов терминала.

QR детектится всегда (pyzbar, при неудаче — OpenCV), а если токена нет, бот
просто переходит к следующему провайдеру. Сырой текст QR пишется в лог — по нему
удобно проверять интеграцию.

## RabbitMQ

```powershell
docker compose up -d rabbitmq
# UI: http://localhost:15672  (homehelper / homehelper)
```

Топологию объявляет **только** скрипт (нужны права `configure`). Бот, notifier
и 1С её не создают — иначе при расхождении аргументов брокер закроет канал
с `406 PRECONDITION_FAILED`.

```powershell
docker compose run --rm --no-deps bot python -m tools.rmq_topology
docker compose run --rm --no-deps bot python -m tools.rmq_topology --status
```

| Очередь | Кто пишет | Кто читает | Назначение |
|---|---|---|---|
| `homehelper.receipts.process` | бот | 1С | входящая очередь источника `telegram`; ack после записи в регистр |
| `homehelper.retry` | брокер (DLX) | — | пауза 60 с и возврат в `homehelper.receipts.process` |
| `homehelper.failed` | 1С | человек / `rmq_consume` | карантин: сырые сообщения, которые не удалось принять |
| `homehelper.notify` | 1С | `notifier` | уведомления пользователю в Telegram |

```
бот ─► homehelper.receipts.process ─► 1С
             │ reject
             ▼
       homehelper.retry (TTL) ─► homehelper.receipts.process

1С ─► homehelper.failed   (парковка непринятых сообщений)
1С ─► homehelper.notify ─► notifier ─► Telegram
```

`homehelper.receipts.process` — это **входящая очередь источника**: в справочнике
`ИсточникиДанныхRabbitMQ` она хранится в реквизите `ОчередьВходящих`, и 1С
читает её оттуда. `homehelper.retry`, `homehelper.failed`, `homehelper.notify` —
общие сервисные очереди интеграции, они заданы в модуле константами.

Если брокер уже использовался со старыми именами `receipts.*`, один раз
выполните `python -m tools.rmq_topology --recreate`: скрипт удалит старые
очереди и создаст новые. Сообщения в очередях при этом теряются — делайте это
до боевого запуска. Если в `.env` явно задан `RABBITMQ_QUEUE`, обновите его
на `homehelper.receipts.process`.

Если `BasicReject` в PinkRabbitMQ окажется с `requeue=true` (DLX не сработает),
включается ручная публикация в `homehelper.retry` — как проверить, написано
в [`docs/1c.md`](docs/1c.md#basicreject-и-dlx).

Бот публикует чек при нажатии «Всё верно», если `RABBITMQ_ENABLED=true`.
Публикация идёт с publisher confirms и `mandatory=True`: если очередь исчезла,
сообщение не «проглотится» молча, а чек останется в SQLite.

Проверить связку и retry отдельно:

```powershell
# положить тестовый чек
docker compose run --rm --no-deps -e RABBITMQ_ENABLED=true bot python -m tools.rmq_smoke
# прочитать и подтвердить
docker compose run --rm --no-deps bot python -m tools.rmq_consume
# прочитать и отклонить: уйдёт в homehelper.retry, вернётся через минуту
docker compose run --rm --no-deps bot python -m tools.rmq_consume --action reject
docker compose exec rabbitmq rabbitmqctl list_queues name messages consumers
```

`notifier` — отдельный контейнер: читает `homehelper.notify` и делает
`sendMessage`. Поллинг Telegram он не запускает, иначе два процесса с одним
токеном будут отбирать друг у друга апдейты.

Бот публикует сообщение с `message_id = receipt_uuid`, `type=receipt` и
`app_id=homehelper-bot`. В 1С ключ идемпотентности — пара
`(Источник, IDСообщения)`; `MessageId` стабилен при повторной доставке, поэтому
дубль не создаёт вторую строку в регистре.

Если сообщение не удалось принять (битое тело, нет идентификатора, исчерпаны
попытки записи), 1С паркует его в `homehelper.failed` — очередь без TTL и DLX.
Посмотреть карантин:

```powershell
docker compose run --rm --no-deps bot python -m tools.rmq_consume --queue homehelper.failed
```

Если RabbitMQ выключен или недоступен, чек всё равно сохраняется в SQLite
со статусом `stored` — ничего не теряется.

Инструкция для 1С (PinkRabbitMQ, универсальный регистр `СообщенияRabbitMQ`,
ack, `x-death`, парковка, уведомления): [`docs/1c.md`](docs/1c.md), готовый
каркас модуля — [`docs/1c_example.bsl`](docs/1c_example.bsl).

Формат сообщения:

```json
{
  "receipt_uuid": "f0c1…",
  "source": "telegram",
  "user_id": 123456789,
  "provider": "qr:proverkacheka",
  "merchant": "Магнит",
  "purchased_at": "2026-11-13T18:20:00",
  "currency": "RUB",
  "total": 362.9,
  "items": [
    {"name": "Молоко 3,2%", "qty": 1, "price": 89.9, "sum": 89.9}
  ],
  "telegram_file_id": "AgACAgI…"
}
```

## Отладка распознавания без Telegram

```powershell
docker compose run --rm --no-deps bot python -m tools.extract фото.jpg
docker compose run --rm --no-deps bot python -m tools.extract чек.jpg --chain demo
```

Печатает размер фото, найденный QR, JSON результата и таблицу.

## Тесты

```powershell
docker compose run --rm --no-deps bot python -m pytest -q
```

## Структура

```
AGENTS.md            память проекта: правила, команды, ритуал ведения
opencode.jsonc       подключает docs/STATUS.md и docs/PLAN.md в контекст
bot/
  __main__.py        запуск, сборка зависимостей
  notifier.py        homehelper.notify → Telegram (отдельный процесс)
  config.py          настройки из .env
  context.py         общие зависимости для хендлеров
  db.py              SQLite: users, receipts
  models.py          ReceiptItem/ReceiptDraft, payload для 1С
  images.py          подготовка фото + детект QR
  formatting.py      таблица «товар — стоимость»
  keyboards.py       инлайн-клавиатуры
  extractors/        base, chain, qr, vlm, demo, parsing, prompts
  handlers/          common, receipts, settings
  middlewares/       whitelist.py — доступ только для ALLOWED_USER_IDS
  queue/             publisher.py, topology.py (единственное описание очередей)
tools/               extract.py, check.py, rmq_smoke.py, rmq_consume.py, rmq_topology.py
docs/                1c.md, 1c_example.bsl, STATUS.md, PLAN.md, DECISIONS.md, JOURNAL.md
tests/               pytest
```

> Память проекта: [`AGENTS.md`](AGENTS.md) — правила и команды,
> [`docs/STATUS.md`](docs/STATUS.md) — что сейчас,
> [`docs/PLAN.md`](docs/PLAN.md) — этапы и чек-боксы,
> [`docs/DECISIONS.md`](docs/DECISIONS.md) — журнал решений,
> [`docs/JOURNAL.md`](docs/JOURNAL.md) — хронология работ.

## Что дальше

Текущий этап и подробные чек-боксы — в [`docs/PLAN.md`](docs/PLAN.md) и
[`docs/STATUS.md`](docs/STATUS.md). Кратко:

- реализовать приём и обработку чеков в 1С по [`docs/1c.md`](docs/1c.md);
- кэш разбора по `sha256` фото, чтобы не платить за повторную отправку;
- статусы чеков в боте: «в очереди», «передан в 1С», «ошибка» (`/status`);
- сравнение качества провайдеров на реальных чеках (данные уже пишутся в `payload`).
