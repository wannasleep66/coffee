set positional-arguments

# Список команд
default:
    @just --list

# Установить зависимости и Git-хук
install:
    uv sync --frozen --group test
    pnpm --dir frontend install --frozen-lockfile
    uv run pre-commit install

# Собрать образы приложения
build:
    docker compose build

# Собрать и запустить стек через Traefik
up:
    docker compose up -d --build

# Остановить стек с сохранением томов
down:
    docker compose down

# Состояние контейнеров
ps:
    docker compose ps

# Следить за логами всех или выбранных сервисов
logs *services:
    docker compose logs -f "$@"

# Запустить зависимости для локальной разработки
infra:
    docker compose up -d db redis centrifugo

# Запустить API на хосте
backend:
    uv run python -m app

# Запустить Vite
frontend:
    pnpm --dir frontend dev

# Создать ревизию в рабочем дереве по локальным моделям
migration message:
    uv run alembic revision --autogenerate -m "$1"

# Применить миграции к PostgreSQL из .env
migrate:
    uv run alembic upgrade head

# Очистить все данные приложения в PostgreSQL из .env, сохранив схему и миграции
db-clear:
    uv run python -m app.db.clear

# Показать зарегистрированные сиды
seeds:
    uv run python -m app.db.seeds --list

# Применить все сиды или один по имени к PostgreSQL из .env
seed name="":
    uv run python -m app.db.seeds ${1:+"$1"}

# Посмотреть текущую ревизию PostgreSQL
migration-current:
    uv run alembic current

# Запустить API-тесты, дополнительные аргументы передаются в pytest
test *args:
    uv run --group test pytest "$@"

# Проверить Python, форматирование, ESLint и типы обоих приложений
lint:
    uv run ruff check app tests
    uv run ruff format --check app tests
    uv run --group test mypy
    pnpm --dir frontend pre-commit

# Отформатировать Python и фронтенд
format:
    uv run ruff format app tests
    pnpm --dir frontend format

# Обновить TypeScript-типы по запущенному API
api:
    pnpm --dir frontend api
