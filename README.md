# coffee

Каркас приложения для симуляции и контроля автобусных рейсов. FastAPI и клиент на React с Mantine UI доступны через Traefik. PostgreSQL хранит данные, Redis доступен как кеш, Centrifugo обслуживает WebSocket-подключения.

## Контракт приложения

В проекте зафиксированы контракты [HTTP API](docs/specs/api.json) и [событий](docs/specs/events.json).

## Запуск

Создай локальный `.env` по образцу `.env.example`. Для `AUTH_SECRET`, `CENTRIFUGO_API_KEY` и `CENTRIFUGO_TOKEN_SECRET` задай три разных значения, сгенерированных командой `openssl rand -hex 32`.

```sh
docker compose up -d --build
```

Открой [coffee](http://localhost:8000) или [Swagger UI](http://localhost:8000/docs). Traefik направляет запросы API и схемы в FastAPI, WebSocket — в Centrifugo, остальные запросы — на фронтенд. Закрытый HTTP API публикации доступен бэкенду по внутреннему адресу.

## Разработка

Из корня выполни `just` для списка команд. `just up` запускает стек, `just test` и `just lint` проверяют изменения, `just migration "описание"` создаёт миграцию, а `just migrate` применяет её.

Для запуска кода на хосте подними только зависимости, затем стартуй FastAPI:

```sh
docker compose up -d db redis centrifugo
uv sync --group test
uv run alembic upgrade head
uv run python -m app
```

В другом терминале запусти фронтенд:

```sh
cd frontend
pnpm install --frozen-lockfile
pnpm api
pnpm dev
```

`pnpm api` читает схему из стандартной ручки FastAPI на порту 8000. Сгенерированные типы хранятся в репозитории. В режиме разработки Vite проксирует HTTP и WebSocket. Основной Compose-стек и локальный API используют один порт, запускай один режим за раз.

Клиент Centrifugo получает короткоживущий JWT через `POST /api/realtime/subscription` и обновляет его через `getToken`. Ручка принимает Bearer JWT сессии. Сервер проверяет подпись и срок действия, переносит `sub` в отдельный токен Centrifugo и подписывает его ключом realtime. Фронт запускает клиент после получения сессии. Ключ HTTP API доступен только серверу. Redis Streams можно задействовать через предоставляемый Dishka Redis-клиент при появлении потребителя.

API-тесты запускает `uv run --group test pytest`. Установи Git-хук командой `uv run pre-commit install`. Соглашения по модулям и DI приведены в [правилах проекта](AGENTS.md).
