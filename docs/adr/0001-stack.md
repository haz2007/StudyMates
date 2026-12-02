# 0001. Стек: FastAPI + PostgreSQL + React

**Статус:** принято · 2026-12-02

## Контекст

Сервису нужны: интервальная арифметика и оптимизация расписания (OR-Tools), фоновые задачи
(синхронизация расписаний, напоминания), Telegram-бот, защита от двойных бронирований и
типобезопасная связь фронтенда с API.

## Решение

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic.
  Python выбран из-за OR-Tools и aiogram; FastAPI даёт OpenAPI-схему без лишнего кода.
- **БД:** PostgreSQL 16. `tstzrange` + exclusion constraint (`btree_gist`) не дают
  забронировать один слот дважды на уровне базы, а не только в коде.
- **Frontend:** React + TypeScript + Vite, TanStack Query для серверного состояния.
- **Контракт API:** бэкенд экспортирует `openapi.json`, фронтенд генерирует из него типы
  (`make api-types`). CI падает, если схема или типы не перегенерированы.

## Последствия

- Изменение API без обновления типов ломает сборку CI, а не прод.
- Два языка в проекте — два набора инструментов (uv/ruff/mypy и npm/oxlint/prettier),
  общие команды собраны в `Makefile`.
