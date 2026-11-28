# coffee

Каркас приложения для симуляции и контроля автобусных рейсов. FastAPI и клиент на React с Mantine UI доступны через Traefik. PostgreSQL хранит данные, Redis доступен как кеш, Centrifugo обслуживает WebSocket-подключения.

[Как проходит прогон — схемы работы воркера, записи GPS, доставки событий и контроля рейсов](docs/processes/README.md)

## Figma прототип интерфейса
https://www.figma.com/design/9OJD6sweuLchqlMkDHHdNw/coffee%E2%80%932026?node-id=0-1&t=NyJK9wgMcNarDpGJ-1

## Контракт приложенияя

В проекте зафиксированы контракты [HTTP API](docs/specs/api.json) и [событий](docs/specs/events.json).

## Запуск

Создай локальный `.env` по образцу `.env.example`. Для `AUTH_SECRET`, `CENTRIFUGO_API_KEY` и `CENTRIFUGO_TOKEN_SECRET` задай три разных значения, сгенерированных командой `openssl rand -hex 32`.

```sh
docker compose up -d --build
```

Открой [coffee](http://localhost:8000) или [Swagger UI](http://localhost:8000/docs). Traefik направляет запросы API и схемы в FastAPI, WebSocket — в Centrifugo, остальные запросы — на фронтенд. Закрытый HTTP API публикации доступен бэкенду по внутреннему адресу.

## Сиды базы

Из корня проекта запусти `just seeds`, чтобы увидеть имена и описания. Для первого заполнения базы из `.env` выполни:

```sh
just migrate
just seed trip-plans
```

`trip-plans` добавляет в пустой каталог восемь демонстрационных маршрутов Тюмени. Для № 1, 8, 36, 55, 62 и 85 взяты городские участки одноимённых автобусных линий OSM между остановками. Время посещений на этих участках расчётное. Трассы, объезды и точки остановки на проезжей части взяты из [OpenStreetMap по Тюмени](https://www.openstreetmap.org/#map=13/57.148/65.550). Маршруты и расписание служат для демонстрации симулятора. Данные © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), лицензия ODbL.

В заполненном каталоге `trip-plans` обновляет оригинальные демонстрационные направления `v1` до `osm-tyumen-v1` и добавляет недостающие демонстрационные маршруты. Времена посещений и планы уже записанных прогонов сохраняются. Направления с пользовательскими изменениями пропускаются. В собранном контейнере команда доступна как `docker compose exec api python -m app.db.seeds trip-plans`.

Проверка `uv run python scripts/check_tyumen_roads.py` сверяет координаты с API OpenStreetMap, проверяет порядок узлов каждой дороги, одностороннее движение и стыки участков в трассах и объездах. Для проверки по сохранённым выгрузкам OSM API передай пути к JSON-файлам аргументами.

Чтобы добавить набор, помести данные, проверку условий запуска и запросы сида в отдельный модуль пакета [app/db/seeds](app/db/seeds). Определи асинхронный обработчик с аргументом `AsyncSession` и зарегистрируй его под постоянным именем с описанием в [SEEDS](app/db/seeds/__init__.py). Обработчик возвращает `True`, если записал данные, и `False`, если пропустил заполнение. Команда управляет транзакцией. При исключении все записи этого запуска откатываются.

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

Тест эфира проверяет HTTP-снимки через PostgreSQL. Чтобы он также проверил подписку, запусти Centrifugo из Compose с ключом API и передай тестам те же значения в `CENTRIFUGO_API_KEY` и `COFFEE_TEST_CENTRIFUGO_TOKEN_SECRET`.

API-тесты запускает `uv run --group test pytest`. Установи Git-хук командой `uv run pre-commit install`. Соглашения по модулям и DI приведены в [правилах проекта](AGENTS.md).
