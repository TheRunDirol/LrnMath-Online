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
| Оперативная память | 2 ГБ |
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
py -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m flask --app server.run run --host 127.0.0.1 --port 5000
```

Сайт откроется на `http://127.0.0.1:5000/`, проверка API — на `http://127.0.0.1:5000/api/v1/health`. Desktop запускается в другом окне PowerShell:

```powershell
.venv\Scripts\python.exe main.py
```

Для облачного входа нужны `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` и серверный `DATABASE_URL` в `.env`. Пример остальных настроек находится в [.env.example](.env.example). Секретные ключи нельзя добавлять в Git или клиентский код. Миграции не запускаются автоматически; перед их применением проверяйте целевую базу. Подробности об импорте учебного каталога — в [docs/local-content-import.md](docs/local-content-import.md).


## Учебный сценарий и архитектура

Студент может повторить определение, решить задачу и найти ошибки в истории попыток. В лаборатории доступны графики и геометрия. Администратор управляет заданиями, переводами и обращениями. Эти функции связывают самостоятельную работу на Windows с общим профилем.

![Главная панель Desktop](website/static/images/desktop-home.png)
![Лаборатория](website/static/images/desktop-math-lab.png)

Сайт и Desktop обращаются к Flask API. Supabase Auth выдаёт сессию. Сервер проверяет JWT и права, затем работает с PostgreSQL через SQLAlchemy. Для повторной отправки одной попытки клиент сохраняет ключ Idempotency-Key. Локальные материалы и SQLite позволяют работать с учебными данными отдельно от облачной БД.

## База и проверка

Для отдельной пустой базы разработки PostgreSQL укажите DATABASE_URL в локальном .env. Для входа настройте тестовый проект Supabase по .env.example. Перед изменением схемы сверьте адрес базы. Из корня проекта в PowerShell выполните

```powershell
.venv\Scripts\python.exe -m flask --app server.app:create_app db current
.venv\Scripts\python.exe -m flask --app server.app:create_app db upgrade
.venv\Scripts\python.exe -m pip install pytest
.venv\Scripts\python.exe -m pytest tests/test_online_api.py -q -k "health_is_public or profile_requires or admin_achievement_crud"
```

Проверки используют SQLite в памяти. Реальные почтовые отправления и вход через Google требуют отдельной конфигурации.

## Команда и ссылки

Хакимов Аян отвечает за Backend, Сисенова Сабина за Frontend.

[Сайт](https://lrn-math-ai-online.vercel.app/) · [Figma](https://www.figma.com/design/ZanMJ3jSO6rxAJi9ahg8im/LrnMath-%E2%80%94-Interactive-Prototype?node-id=0-1) · [Установщик](https://github.com/TheRunDirol/LrnMath-Online/releases/latest)
