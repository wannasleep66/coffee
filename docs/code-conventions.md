# Соглашения по коду

## Предметный модуль

Размещай код фичи в `app/modules/<feature>/`. В `router.py` описывай HTTP, в `schemas.py` — входные и выходные модели Pydantic. В `service.py` держи правила сценария, в конкретном `repository.py` — запросы SQLAlchemy. Давай методам имена операций модуля, например `list_routes()` и `get_direction(direction_id)`. Для простого health-эндпоинта достаточно роутера.

Функции, которым не нужен экземпляр или класс, объявляй на уровне модуля. Это правило действует для всего Python-кода проекта.

Зависимости передавай через конструктор. В `di.py` модуля провайдер Dishka явно связывает репозиторий с сессией и сервис с репозиторием. Например, для чтения плана рейса:

```python
class ModuleProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide
    def repository(self, session: AsyncSession) -> TripPlanRepository:
        return TripPlanRepository(session=session)

    @provide
    def service(self, repository: TripPlanRepository) -> TripPlanService:
        return TripPlanService(repository=repository)
```

Подключай модуль в двух местах. В `app/di.py` импортируй `ModuleProvider as TripPlanModuleProvider` и передай его экземпляр в `make_async_container(...)` внутри `make_container()`. В `app/routes.py` импортируй роутер и добавь его через `app.include_router(trip_plan_router)` внутри `use_routes(app)`. В `app/core/server.py` функция `setup_server()` собирает FastAPI и возвращает настроенный `uvicorn.Server`. В `app/bootstrap.py` функция `bootstrap()` запускает его через `await server.serve()`. Когда появится воркер, опиши его в `app/core/worker.py` и подключи в `bootstrap()`.

Настройки читай через pydantic-settings при запуске приложения. Для каждого параметра используй одно имя. Структуры с известным составом полей описывай типами. Например, для момента отправления в схеме расписания используй `AwareDatetime`, чтобы OpenAPI объявлял формат `date-time`, а Pydantic проверял наличие часового пояса.

### Модуль по файлам

Учебный пример для будущего каталога F01. В работающем каркасе регистрацию провайдера и роутера можно посмотреть в [app/di.py](../app/di.py) и [app/routes.py](../app/routes.py).

| Файл модуля | Пример ответственности |
|---|---|
| `domain.py` | `RouteSummary(route_id, name, directions)` — доменная модель, которую сервис возвращает роутеру. |
| `models.py` | ORM-модель `Direction` хранит внешний ключ на `Route`. |
| `repository.py` | `list_routes()` загружает маршруты с направлениями через `selectinload` и возвращает доменные объекты. |
| `service.py` | `TripPlanService(repository)` выполняет сценарий и возвращает `list[RouteSummary]`. |
| `schemas.py` | `RouteSummarySchema` описывает публичные поля ответа и вложенный список направлений. |
| `router.py` | HTTP-обработчик получает сервис из Dishka и собирает Pydantic-ответ. Пример ниже в разделе про контракт. |
| `di.py` | `ModuleProvider` регистрирует репозиторий и сервис в области запроса. |

Небольшой пример чтения одного направления показывает, где меняется тип данных. Типы ниже относятся к разным файлам одного учебного модуля.

```python
# domain.py
@dataclass(frozen=True)
class DirectionSummary:
    direction_id: str
    from_stop_name: str
    to_stop_name: str


# models.py
class Direction(Base):
    __tablename__ = "directions"

    direction_id: Mapped[str] = mapped_column(unique=True)
    from_stop_name: Mapped[str]
    to_stop_name: Mapped[str]


# repository.py
class DirectionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find(self, direction_id: str) -> DirectionSummary | None:
        row = await self.session.scalar(
            select(Direction).where(Direction.direction_id == direction_id)
        )
        if row is None:
            return None
        return DirectionSummary(row.direction_id, row.from_stop_name, row.to_stop_name)


# service.py
class DirectionService:
    def __init__(self, repository: DirectionRepository) -> None:
        self.repository = repository

    async def get(self, direction_id: str) -> DirectionSummary:
        direction = await self.repository.find(direction_id)
        if direction is None:
            raise EntityNotFoundError("direction_not_found")
        return direction


# schemas.py
class DirectionSummarySchema(BaseModel):
    direction_id: str
    from_stop_name: str
    to_stop_name: str
```

## Настройки и провайдеры

Каждому компоненту соответствует свой класс настроек и префикс. В [config.py](../app/core/config.py) это `AppSettings` (`APP_`), `DatabaseSettings` (`POSTGRES_`), `CacheSettings` (`REDIS_`)  , `AuthSettings` (`AUTH_`) и `RealtimeSettings` (`CENTRIFUGO_`). Каждый класс наследует `BaseSettings` и сам указывает `env_file=".env"` и свой `env_prefix`. Переменные процесса имеют приоритет над файлом. Если у компонента другой источник, укажи его в классе этого компонента через `settings_customise_sources`. Например, YAML-секцию читает `YamlConfigSettingsSource`.

[SettingsProvider](../app/core/di.py) выдаёт типизированные секции. [DatabaseProvider](../app/db/di.py) управляет engine и сессиями, [CacheProvider](../app/core/cache.py) — Redis, а [RealtimeModuleProvider](../app/modules/realtime/di.py) — HTTP-транспортом Centrifugo. Каждый провайдер отвечает за свой ресурс. Комбинируй их экземпляры в [make_container()](../app/di.py).

## Доменные модели и HTTP-схемы

Сервисы, репозитории и соседние модули обмениваются доменными моделями. Их поля и типы выражают понятия из предметного словаря. Репозиторий преобразует результат запроса SQLAlchemy в доменную модель перед возвратом в сервис.

Pydantic-схемы в `schemas.py` описывают публичный HTTP-контракт. Для запроса с телом FastAPI валидирует JSON по входной схеме, а роутер собирает из проверенных полей доменную модель и передаёт её сервису. На обратном пути роутер преобразует результат сервиса в схему ответа. Поля, обязательность и имена в JSON задаёт эта схема.

Для операции с телом запроса преобразование выполняется в обратную сторону. Ниже пример входной границы для записи направления. Каталог F01 предоставляет только чтение, поэтому этот пример служит образцом для будущей операции записи.

```python
class DirectionRequest(BaseModel):
    direction_id: str
    from_stop_name: str
    to_stop_name: str


def to_domain(request: DirectionRequest) -> DirectionSummary:
    return DirectionSummary(
        direction_id=request.direction_id,
        from_stop_name=request.from_stop_name,
        to_stop_name=request.to_stop_name,
    )
```

## ORM и миграции

Наследуй ORM-модели от [Base](../app/db/models.py). База задаёт целочисленный первичный ключ `id`, поддержку `AsyncAttrs` и общую `MetaData` для Alembic. Таблицы называй во множественном числе в `snake_case`. Для публичного строкового идентификатора используй отдельную уникальную колонку, когда это требует контракт.

Имена объектов PostgreSQL строятся по соглашениям PickmeGo и Pickmechat. Для таблицы `directions` получатся `directions_pkey`, `directions_direction_id_key`, `directions_route_id_fkey` и `directions_route_id_idx`. Для `CheckConstraint` указывай смысловое имя: `name="positive_duration"` даёт `directions_positive_duration_check`. Для нескольких составных ограничений с одинаковой первой колонкой задавай разные явные имена.

Подключай [миксины](../app/db/mixins.py) по полям, которые нужны модели. `CreatedAtMixin` добавляет `created_at`, `UpdatedAtMixin` — `updated_at`, `TimestampMixin` объединяет оба. PostgreSQL заполняет время при вставке, SQLAlchemy обновляет `updated_at` при UPDATE. `SoftDeleteMixin` добавляет nullable `deleted_at`. Репозиторий отмечает удаление и явно выбирает активные строки через `deleted_at.is_(None)`.

При добавлении таблицы импортируй модуль её моделей в [окружении Alembic](../app/db/migrations/env.py), чтобы таблица появилась в `Base.metadata`. Создай ревизию через `just migration "описание изменения"`, проверь операции upgrade и downgrade в `app/db/migrations/versions/`, затем выполни `just migrate`.

## Сессия и транзакция

| Объект | Scope Dishka | Кто использует |
|---|---|---|
| `AsyncEngine` и его пул соединений | `APP` | Одна фабрика сессий на экземпляр приложения |
| `async_sessionmaker[AsyncSession]` | `APP` | Провайдер вызывает фабрику для каждого запроса, которому нужна БД |
| `AsyncSession` | `REQUEST` | Все репозитории одного запроса получают одну сессию |

Например, два одновременных запроса к каталогу используют общий engine и две разные сессии. Закрывай engine через `await engine.dispose()` при закрытии контейнера. Функции SQLAlchemy храни в [session.py](../app/db/session.py), а время жизни ресурсов задавай в [di.py](../app/db/di.py). Провайдер запроса использует транзакционную сессию:

```python
@provide(scope=Scope.REQUEST)
async def session(
    self, factory: async_sessionmaker[AsyncSession]
) -> AsyncIterator[AsyncSession]:
    async with open_session(factory) as session:
        yield session
```

Контекст `factory.begin()` открывает сессию и транзакцию, фиксирует изменения при успешном выходе, откатывает при исключении и закрывает сессию. Когда два репозитория участвуют в одной записи, результат фиксируется целиком. Для получения выданного БД идентификатора репозиторий может вызвать `flush()`. Изменения схемы PostgreSQL оформляй миграциями Alembic в `app/db/migrations/versions/`.

## Контракт FastAPI и React

Опиши параметры, успешный ответ и предусмотренные ошибки в FastAPI. Роут получает сервис через `FromDishka`. Например, в F01 метод `TripPlanService.list_routes()` возвращает доменные объекты `RouteSummary`. Если имена полей совпадают, Pydantic может собрать ответ по атрибутам этих объектов:

```python
@router.get("/api/routes")
@inject
async def list_routes(
    service: FromDishka[TripPlanService],
) -> list[RouteSummarySchema]:
    routes = await service.list_routes()
    return [
        RouteSummarySchema.model_validate(route, from_attributes=True)
        for route in routes
    ]
```

Для ошибки согласуй статус и форму тела в обработчике и в `responses` эндпоинта. Например, для неизвестного направления F01 возвращает `404` с телом `{"code":"direction_not_found"}`.

При изменении API запусти бэкенд и выполни `pnpm api` из `frontend/`. Генератор читает стандартную ручку FastAPI `http://localhost:8000/openapi.json`. Добавь обновлённый `src/shared/api/schema/generated.ts` в коммит.

В `shared/api/instance.ts` собери клиент один раз:

```ts
import createFetchClient from "openapi-fetch";
import createReactQueryClient from "openapi-react-query";
import type { paths } from "./schema";

export const fetchClient = createFetchClient<paths>({
  baseUrl: import.meta.env.VITE_API_URL ?? "",
});
export const rqClient = createReactQueryClient(fetchClient);
```

В компоненте вызывай метод библиотеки. Типы пути, параметров и ответа берутся из сгенерированной схемы:

```ts
const direction = rqClient.useQuery("get", "/api/directions/{direction_id}", {
  params: { path: { direction_id: directionId } },
});
```

## Структура фронтенда

Для UI используй компоненты Mantine. Настройки Mantine, TanStack Query и realtime размещай в `app/providers/`. Собирай провайдеры вокруг `App` в корневом маршруте `app/router.tsx`. В `app/` собирай роутер и провайдеры, в `features/` размещай экраны и логику фич, в `shared/` — общий клиент API и переиспользуемые компоненты. Импорты между слоями направлены вниз от `app` к `features` и `shared`. Используй правила размещения файлов и границ модулей из конфигурации `eslint-plugin-project-structure` проекта vkmax-mobilization.

Порог группировки фичи, имена файлов хуков, публичные импорты и экспорт страниц описаны в [инструкциях для фронтенда](../frontend/AGENTS.md).

## Проверки

Пиши только API-тесты на pytest. Вызывай эндпоинт HTTP-клиентом и проверяй статус и тело по спецификации. Данные для сценария готовь в фикстуре. Например, для БД с пустым каталогом:

```python
def test_empty_route_catalog(client: TestClient) -> None:
    response = client.get("/api/routes")

    assert response.status_code == 200
    assert response.json() == []
```

Проверяй и предметные правила через API. Например, для кольцевого направления запроси направление по ID и проверь, что у двух посещений одной остановки сохранились порядок и разные `visit_id`.

В корневом pre-commit запускай Ruff и mypy для изменений Python, ESLint, Prettier в режиме проверки и `tsc -b` для изменений фронтенда. Настройки Python храни в `pyproject.toml`, структуру фронтенда и направление импортов — в `frontend/eslint/` и `frontend/eslint.config.js`. API-тесты запускай отдельно командой `uv run --group test pytest`.


## Сессия и realtime

Защищённый роут принимает `SessionDep` из [core/security.py](../app/core/security.py). FastAPI извлекает Bearer-токен, а [Encryptor](../app/core/encryptor.py) проверяет подпись, срок действия и идентификатор сессии. Пример — [выдача токена Centrifugo](../app/modules/realtime/router.py). Идентификатор клиента берётся из проверенной сессии. Для подписи подключения используется отдельный ключ Centrifugo.

### Контракт события

Публикация содержит два обязательных поля. `type` — стабильное имя события в `snake_case`, а `payload` — объект с данными именно этого типа. Канал задаёт аудиторию и передаётся отдельно при публикации и подписке.

Учебный пример для будущего модуля прогонов — событие `run_started` в канале `public:runs`:

```json
{"type": "run_started", "payload": {"run_id": "run_42"}}
```

Добавляй реальное событие вместе со сценарием, который его публикует и обрабатывает. Время события, идентификатор и версию вводи, когда потребителю потребуется соответствующая гарантия.

### Публикация из бэкенда

- Описывай публичный формат в `app/modules/realtime/events.py`. Для каждого типа задай своё значение `Literal` и Pydantic-модель payload. Например, у `RunStartedEvent` поле `type: Literal["run_started"]`, а `payload: RunStartedPayload` содержит строковый `run_id`. Несколько моделей объединяй в тип событий с дискриминатором `type`.
- Предметный сервис работает с доменными моделями. На границе публикации собери из результата сценария типизированное событие и передай его в `RealtimeTransport.publish(channel, event)`. Транспорт принимает объявленные типы событий, сериализует через `model_dump(mode="json")` и передаёт результат в поле `data` Centrifugo.
- При добавлении события включи его публичную схему и вложенную модель payload в `components.schemas` стандартного `/openapi.json`. Выполни `pnpm api` из `frontend/` и проверь, что в сгенерированном TypeScript тип события однозначно определяет тип payload.

### Подписка и обработка на фронте

Фича вызывает [useRealtime](../frontend/src/shared/model/realtime.ts) для выбранного канала. При активной сессии передавай хуку объект с параметрами подключения и обработчиками событий, при выходе — `null`. Предикат `isEvent` проверяет поддерживаемые типы и поля payload. В `onResubscribed` обновляй затронутые запросы TanStack Query. Хук владеет клиентом и подпиской. Обработчик `onEvent` определяет, какие данные конкретной фичи обновить.

1. После появления сессии создай клиент через `createRealtimeClient(getSessionToken)`. Для первоначального подключения и обновления JWT callback `getToken` запрашивает `POST /api/realtime/subscription` с актуальным Bearer-токеном. Зарегистрируй обработчик `publication`, подпишись на канал и вызови `connect()`. Повторные подключения выполняет SDK.
2. Принимай `publication.data` как `unknown`. Проверь `type` и обязательные поля соответствующего payload, затем передай типизированное событие в диспетчер. Неизвестный тип или повреждённый payload пропусти и продолжай принимать публикации.
3. Вызывай актуальный `onEvent` из эффекта через `useEffectEvent`, чтобы ререндер использовал свежие данные и сохранял действующее соединение. При выходе, смене сессии или канала сними слушатели, удали подписку из клиента и закрой соединение.
4. В диспетчере выбирай действие по `event.type`. Например, при будущем `run_started` инвалидируй запрос списка прогонов в TanStack Query. После восстановления подписки также обнови затронутые запросы через HTTP API: публикация могла прийти во время разрыва связи.
