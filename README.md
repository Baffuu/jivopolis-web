# 🦎 Живополис · Telegram Mini App

Полноценный симулятор городской жизни в формате **Telegram Mini App** + **aiogram 3 бота** на современном стеке:

- **Backend:** FastAPI + SQLAlchemy (async SQLite / PostgreSQL) + aiogram 3 + Edge-TTS / Piper VITS (`71.0 FM`)
- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS + Web Audio SFX
- **Графика:** иллюстрированные портреты 5 рас (`🐱`, `🐶`, `🦝`, `🐸`, `🦉`), 7 атмосферных сцен локаций и **36 послойных WebP-масок и аксессуаров** (`frontend/public/art/masks/`) поверх каждого персонажа

---

## Возможности игры

- **Живой город и транспорт:** 36 остановок, метро (4 ветки с пересадками), троллейбус, борисовский трамвай, пригородные электрички, поезда, сельские автобусы, самолёты и своя машина.
- **Прогрессия и экономика:** уровни, 5 рас с пассивными перками, жильё в городе и готовка на плите, ежедневные квесты, хроника жизни, биржа криптовалют, Барахолка, Оскар, банк и казино.
- **Профессии и активности:** ферма со своим стадом коров, шахта и переработка, QTE-рыбалка, доставка пиццы Owlpizza, Арена PvP/PvE, квизы.
- **Кланы и социалка:** штаб, казна, постройки (почта, столовая, аптека, ферма), кооперативный патруль района и хакерские налёты.
- **Радио 71.0 FM «Голос Котая»:** живой голосовой эфир дикторов (`Дмитрий` / `Светлана`) с тёплой ламповой FM-эквализацией и локальным нейро-резервом Piper VITS.
- **Интеграция с Telegram:**
  - пуш-уведомления в ЛС о прибытии, переводах, подарках, лечении и атаках;
  - инлайн-режим (`@бот` в любом чате) для визитки, локации и приглашения друзей;
  - донат «☕ Тюленям на чай» через Telegram Stars (`XTR`) или платёжного провайдера.

---

## Быстрый старт (локальная разработка)

### 1. Бэкенд
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8010
```

### 2. Фронтенд (Vite dev-режим)
```powershell
cd frontend
npm install
npm run dev
```

---

## Запуск закрытого онлайн бета-теста в Telegram (`run_beta.bat`)

1. Создайте бота в [@BotFather](https://t.me/BotFather) и впишите `BOT_TOKEN` в `.env`.
2. Укажите `ADMIN_IDS=<ваш_Telegram_ID>` и при желании `BETA_USER_IDS=<id1>,<id2>` в `.env` (пустой `BETA_USER_IDS` оставляет вход открытым при условии пустого белого списка в БД).
3. Установите `cloudflared` (`winget install Cloudflare.cloudflared`).
4. Запустите из `cmd` / двойным кликом:
   ```bat
   run_beta.bat -ResetTestDb
   ```
   Скрипт сам соберёт `frontend/dist`, поднимет бесплатный HTTPS-туннель Cloudflare, переключит сервер в защищённый режим `ENV=prod` (обязательная проверка подписи `X-Telegram-Init-Data`) и зарегистрирует кнопку меню Mini App в Telegram.

---

## Команды бота

- `/start` — открыть мини-приложение
- `/id` — узнать свой Telegram ID
- `/donate` — поддержать проект («☕ Тюленям на чай»)
- `/help` — список команд

**Админ-команды (`ADMIN_IDS`):**
- `/beta_add <id> [заметка]` — выдать доступ в закрытую бету (динамически в БД, без перезапуска)
- `/beta_del <id>` — убрать игрока из белого списка
- `/beta_list` — показать текущий режим и список тестеров
- `/stats` — статистика игроков, кланов и казны
- `/give <id> <сумма|item_key> [кол-во]` — выдать игровую валюту или предмет
- `/ban <id>` / `/unban <id>` — блокировка / разблокировка игрока

---

## Деплой 24/7 через Docker

```bash
docker build -t jivopolis-web .
docker run -d -p 8010:8010 \
  -e ENV=prod \
  -e DEBUG=false \
  -e BOT_TOKEN=... \
  -e WEBAPP_URL=https://your-domain.example \
  -e ADMIN_IDS=123456789 \
  -v jivopolis_data:/app/data \
  -e DATABASE_URL=sqlite+aiosqlite:///./data/jivopolis.db \
  jivopolis-web
```

## Тесты и проверка сборки

```powershell
.\.venv\Scripts\python.exe -m pytest -v
cd frontend && npm run build
```
