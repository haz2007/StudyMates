<p align="center">
  <img src="brand/logo-horizontal.svg" alt="StudyMates" width="360">
</p>

<p align="center">
  <a href="https://github.com/haz2007/StudyMates/actions/workflows/ci.yml"><img src="https://github.com/haz2007/StudyMates/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12-blue" alt="Python 3.12">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT">
</p>

**StudyMates** — сервис для репетиторов, учеников и родителей. Он сам находит время для
занятий с учётом расписания пар, дороги и личных правил репетитора («не раньше чем через час
после пар», «не больше трёх уроков в день»), а затем сопровождает обучение: напоминания в
Telegram, домашние задания, непонятные темы, прогресс и оплата.

> Проект в разработке. Текущий этап и план — в [docs/PLAN.md](docs/PLAN.md).

## Возможности

| Статус | Что |
|---|---|
| ✅ | Каркас: API, база данных, миграции, фронтенд, Docker, CI |
| ✅ | Пользователи и роли: репетитор, ученик, родитель; приглашения, семейный доступ с согласием 18+ |
| ✅ | Расписание пар: шаблон с чётными/нечётными неделями, импорт ICS по ссылке и файлом, фоновая синхронизация, календарь занятости |
| ✅ | Движок правил и свободные слоты: рабочие часы, буферы и дорога по местам и формату пары (очно или онлайн), выходные, лимиты; жёсткие и мягкие правила, объяснение «почему нельзя», редактор с живым превью |
| ✅ | Занятия: запись учеником и родителем, подтверждение или автоподтверждение, регулярные занятия, перенос и отмена с поздней отменой, защита от двойных записей в Postgres, конфликты с изменившимся расписанием |
| 🔜 | Telegram-бот с напоминаниями |
| 📋 | Домашка, непонятные темы, оценки, оплата через ЮKassa, автораспределение недели |

## Стек

- **Backend:** Python 3.12 · FastAPI · SQLAlchemy 2 (async) · Alembic · PostgreSQL 16 · Redis · Celery
- **Frontend:** React 19 · TypeScript · Vite · TanStack Query · Tailwind CSS · shadcn/ui · FullCalendar
- **Инфраструктура:** Docker Compose · GitHub Actions · pre-commit

Почему так — в [docs/adr/](docs/adr/).

## Быстрый старт

Нужен только Docker:

```bash
cp .env.example .env
make dev            # или: docker compose up --build
```

| Что | Адрес |
|---|---|
| Приложение | http://localhost:5173 |
| API и документация | http://localhost:8000/docs |
| Почта (Mailpit) | http://localhost:8025 |

### Без Docker

Нужны Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22 и PostgreSQL 16.

```bash
make install                                  # зависимости бэкенда и фронтенда
make migrate                                  # миграции
cd backend && uv run uvicorn app.main:app --reload
cd frontend && npm run dev                    # в другом терминале
make worker                                   # фоновые задачи (нужен Redis)
```

## Разработка

```bash
make help        # все команды
make test        # тесты (бэкенду нужен Postgres: docker compose up -d db)
make lint        # линтеры
make typecheck   # mypy + tsc
make api-types   # после изменения API: обновить openapi.json и типы фронтенда
```

Перед первым коммитом: `uvx pre-commit install`.

## Структура

```
backend/    FastAPI-приложение, миграции, тесты
frontend/   React-приложение
brand/      логотип, иконки, цвета
docs/       план разработки и архитектурные решения (ADR)
```

## Лицензия

[MIT](LICENSE)
