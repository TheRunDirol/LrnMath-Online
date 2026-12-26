# LrnMath

LrnMath — учебная платформа по математике: сайт с личным кабинетом и администрированием, а также Windows-приложение с офлайн-уроками. Аккаунт и подтверждённый прогресс синхронизируются через сервер.

## Технологии

| Часть | На чём работает |
| --- | --- |
| Website | HTML, CSS и JavaScript; страницы и API отдаёт Flask на Vercel |
| Backend | Python, Flask, SQLAlchemy, Flask-Migrate (Alembic) |
| Облачная база | PostgreSQL в Supabase: профили, учебный каталог, ответы, прогресс, XP, уведомления и обращения в поддержку |
| Авторизация и файлы | Supabase Auth (email/пароль и Google OAuth), Supabase Storage |
| Ограничение запросов | Flask-Limiter; в Production используется Redis |
| Desktop | Python и PySide6; локальная SQLite сохраняет данные для офлайн-работы |
| Математика и графики | SymPy, NumPy и Matplotlib |

PostgreSQL и SQLite выполняют разные задачи: **сайт работает с PostgreSQL**, а **Desktop хранит офлайн-данные в SQLite** и синхронизирует их через Flask API. Ключ ИИ не требуется для просмотра уроков и обычной практики.

## Системные требования

| Компонент | Требования |
| :--- | :--- |
| Операционная система | Windows 10 x64 |
| Процессор | 2 ядра, 2 ГГц |
| Оперативная память | 4 ГБ |
| Свободное место на диске | 1 ГБ |
| Разрешение экрана | 1366 × 768 (масштаб 100%) |
| Графический адаптер | Встроенная графика |

## Структура проекта

| Путь | Назначение |
| --- | --- |
| `website/` | HTML-страницы, стили, скрипты и изображения сайта |
| `server/app/` | Flask API, модели базы, авторизация и серверная логика |
| `server/flask_migrations/` | Миграции PostgreSQL через Alembic |
| `ui/` | Окна и виджеты Desktop |
| `core/` | Учебный каталог и основная логика Desktop |
| `database/` | Локальное хранилище Desktop |
| `data/` | Исходные JSON-уроки, вопросы и справочники для офлайн-режима |
| `graph/` | Построение графиков и математические визуализации |
| `scripts/` | Проверки, подготовка сайта и импорт материалов |
| `installer/` | Сценарий Inno Setup и оформление установщика |
| `tests/` | Автоматические проверки |
| `docs/` | Подробные инструкции |
| `app.py`, `vercel.json` | Точка входа и сборка сайта на Vercel |
| `main.py` | Точка входа Desktop |

## Локальный запуск на Windows

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m flask --app server.run run --host 127.0.0.1 --port 5000
```

Сайт откроется на `http://127.0.0.1:5000/`, проверка API — на `http://127.0.0.1:5000/api/v1/health`. Desktop запускается в другом окне PowerShell:

```powershell
.venv\Scripts\python.exe main.py
```

Для облачного входа нужны `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` и серверный `DATABASE_URL` в `.env`. Пример остальных настроек находится в [.env.example](.env.example). Секретные ключи нельзя добавлять в Git или клиентский код. Миграции не запускаются автоматически; перед их применением проверяйте целевую базу. Подробности об импорте учебного каталога — в [docs/local-content-import.md](docs/local-content-import.md).

## ССЫЛКА НА САЙТ С ДЕПЛОЕМ VERCEL
https://lrn-math-ai-online.vercel.app/
