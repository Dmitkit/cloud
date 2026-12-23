# Двухконтейнерная система: FastAPI + PostgreSQL в Docker

Учебный проект: сеть из **двух Docker-контейнеров**.

- **`db`** — база данных PostgreSQL 16 (собственный `Dockerfile`, схема и стартовые данные в `db/init.sql`).
- **`api`** — точка входа на FastAPI (собственный `Dockerfile`), которая читает и записывает данные в БД по внутренней сети Docker.
- Данные хранятся в **именованном томе `db_data`** и не исчезают при перезапуске или пересоздании контейнеров.

Репозиторий: <https://github.com/Dmitkit/cloud>

## Архитектура

```text
                 Docker network: cloud-lab_backend (bridge)
┌───────────────┐   HTTP :8080   ┌──────────────────────┐   postgresql://db:5432   ┌────────────────────────┐
│ curl / Swagger│ ─────────────▶ │ api — точка входа    │ ───────────────────────▶ │ db — PostgreSQL 16     │
│ localhost     │                │ FastAPI + Uvicorn    │                          │ /var/lib/postgresql/…  │
└───────────────┘                └──────────────────────┘                          └───────────┬────────────┘
                                                                                              │
                                                                                    том db_data (named volume)
```

- Наружу опубликован только порт API (`8080`). Порт БД `5432` доступен только внутри сети `backend`, из контейнера `api` БД доступна по имени сервиса `db`.
- `api` стартует только после того, как healthcheck контейнера `db` перейдёт в состояние `healthy`.
- `api` запускается от непривилегированного пользователя.

## Состав репозитория

```text
.
├── api/
│   ├── Dockerfile           # образ точки входа
│   ├── requirements.txt     # зафиксированные версии зависимостей
│   └── app/
│       ├── main.py          # маршруты FastAPI
│       ├── database.py      # подключение к PostgreSQL
│       ├── schemas.py       # Pydantic-схемы
│       └── config.py        # настройки из переменных окружения
├── db/
│   ├── Dockerfile           # образ БД
│   └── init.sql             # таблица items и стартовые данные
├── examples/
│   └── create-item.json     # тело запроса для POST /items
├── tests/
│   ├── test_api.py          # интеграционные тесты API
│   └── test_persistence.py  # проверка сохранности данных при перезапуске
├── .env.example             # пример переменных окружения
├── .github/workflows/ci.yml # CI: сборка и запуск тестов на GitHub Actions
├── docker-compose.yml       # описание всей системы
└── README.md
```

## Требования

- Docker Engine или Docker Desktop с плагином Docker Compose v2 (`docker compose version`).
- Python 3.9+ на хосте — только для запуска автоматических тестов (используется одна стандартная библиотека, `pip install` не нужен).
- `curl` — для ручных проверок.

## Запуск

```bash
git clone https://github.com/Dmitkit/cloud.git
cd cloud

# Сборка образов и запуск; --wait дожидается статуса healthy у обоих контейнеров
docker compose up --build -d --wait

docker compose ps
```

После запуска:

- API: <http://localhost:8080>
- Swagger UI: <http://localhost:8080/docs>
- healthcheck: <http://localhost:8080/health>

Остановить систему без потери данных:

```bash
docker compose down
```

## Эндпоинты

| Метод    | Путь              | Назначение                                              |
|----------|-------------------|---------------------------------------------------------|
| `GET`    | `/`               | Краткая информация о сервисе                            |
| `GET`    | `/health`         | Проверка API и доступности БД (`SELECT 1`)              |
| `GET`    | `/items?limit=20` | Список записей из БД (`limit` от 1 до 100)              |
| `GET`    | `/items/{id}`     | Одна запись по идентификатору                           |
| `POST`   | `/items`          | Создать запись (`name` — 1…120 символов, `description` — до 1000) |
| `DELETE` | `/items/{id}`     | Удалить запись                                          |
| `GET`    | `/docs`           | Swagger UI                                              |

Пример ответа `GET /items/1`:

```json
{
  "id": 1,
  "name": "Изучить Docker Compose",
  "description": "Поднять два контейнера и проверить связь по имени сервиса db.",
  "created_at": "2026-12-23T00:13:53.840523Z"
}
```

## Ручное тестирование

> В Windows PowerShell 5.1 команда `curl` — это алиас `Invoke-WebRequest`, поэтому используйте `curl.exe`. В PowerShell 7+, Git Bash, WSL и Linux/macOS работает `curl`.

### 1. Проверить, что точка входа отвечает и видит БД

```bash
curl -sS http://localhost:8080/health
# {"status":"ok","database":"up"}
```

### 2. Прочитать данные из БД через точку входа

```bash
curl -sS http://localhost:8080/items
curl -sS "http://localhost:8080/items?limit=2"
curl -sS http://localhost:8080/items/1
```

При первом запуске в БД уже есть три стартовые записи из `db/init.sql`.

### 3. Создать запись через точку входа

Тело запроса лежит в `examples/create-item.json`:

```json
{
  "name": "Запись для проверки сохранности",
  "description": "Создана через точку входа POST /items"
}
```

```bash
curl -sS -X POST http://localhost:8080/items \
  -H "Content-Type: application/json" \
  --data-binary "@examples/create-item.json"
```

В ответе придёт созданная запись с `id`, например `4`. Запомните этот `id`.

Проверьте её чтение:

```bash
curl -sS http://localhost:8080/items/4
```

Удалить запись (необязательно):

```bash
curl -i -X DELETE http://localhost:8080/items/4
# HTTP/1.1 204 No Content
```

### 4. Продемонстрировать сохранность данных

Создайте запись (см. шаг 3) и запомните её `id`, затем перезапустите контейнеры:

```bash
docker compose restart
docker compose up -d --wait
curl -sS http://localhost:8080/items/4
```

Запись на месте. Теперь удалите контейнеры и сеть (том `db_data` при этом сохраняется, потому что `-v` не указан) и поднимите систему заново:

```bash
docker compose down
docker compose up -d --wait
curl -sS http://localhost:8080/items/4
```

Запись по-прежнему в БД: контейнеры пересозданы, а данные лежат в именованном томе.

## Автоматические тесты

Перед запуском тестов система должна быть поднята (`docker compose up --build -d --wait`).

```bash
python tests/test_api.py
python tests/test_persistence.py
```

В Linux/macOS при необходимости замените `python` на `python3`.

**`tests/test_api.py`** — 7 интеграционных тестов через HTTP:

- `/health` и `/` отвечают корректно, БД доступна;
- `GET /items` возвращает стартовые данные и соблюдает `limit`;
- полный цикл `POST → GET → список → DELETE → 404`;
- валидация (`422`) для пустого/слишком длинного `name`, длинного `description`, `null` и неверных параметров;
- `404` для несуществующих записей и маршрутов.

**`tests/test_persistence.py`** — сценарий проверки персистентности:

1. создаёт уникальную запись через `POST /items`;
2. выполняет `docker compose restart` и проверяет запись через `GET /items/{id}`;
3. выполняет `docker compose down` (без `-v`) и `docker compose up -d`, снова проверяет запись;
4. удаляет тестовую запись, чтобы не засорять базу.

Пример успешного завершения:

```text
PASS: данные сохраняются при перезапуске и пересоздании контейнеров.
```

Те же тесты запускаются в GitHub Actions (`.github/workflows/ci.yml`) при каждом push и pull request.

## Как обеспечивается сохранность данных

```yaml
services:
  db:
    volumes:
      - db_data:/var/lib/postgresql/data

volumes:
  db_data:
```

- PostgreSQL хранит файлы БД в каталоге `/var/lib/postgresql/data`, который подключён к именованному тому `db_data`.
- `docker compose restart` перезапускает процессы в тех же контейнерах — том остаётся на месте.
- `docker compose down` удаляет контейнеры и сеть, но **не удаляет именованные тома**. При следующем `docker compose up` создаётся новый контейнер `db`, который подключает тот же том с данными.
- `db/init.sql` выполняется официальным entrypoint-ом PostgreSQL **только один раз** — когда каталог данных пуст (том создан впервые). При последующих запусках скрипт не запускается и существующие данные не перезаписываются.
- `docker compose down -v` **удаляет том и все данные**. Следующий запуск создаст пустую БД и заново применит `init.sql`.

## Конфигурация

Все параметры имеют значения по умолчанию, поэтому для локального запуска `.env` не обязателен. Чтобы изменить настройки, скопируйте `.env.example` в `.env`:

```bash
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
```

| Переменная           | По умолчанию | Назначение                                                       |
|----------------------|--------------|------------------------------------------------------------------|
| `DOCKERHUB_USER`     | `local`      | Префикс имён образов: `<DOCKERHUB_USER>/items-api` и `/items-db` |
| `API_PORT`           | `8080`       | Порт API на хосте (внутри контейнера всегда `8000`)              |
| `POSTGRES_USER`      | `app`        | Пользователь PostgreSQL                                          |
| `POSTGRES_PASSWORD`  | `app_secret` | Пароль PostgreSQL (значение только для локального запуска)      |
| `POSTGRES_DB`        | `appdb`      | Имя базы данных                                                  |

Дополнительные переменные контейнера `api` (заданы в `docker-compose.yml`): `DATABASE_URL`, `DB_CONNECT_ATTEMPTS=30`, `DB_CONNECT_DELAY=1` — количество и интервал попыток подключения к БД при старте.

> Если изменить `POSTGRES_USER`/`POSTGRES_PASSWORD`/`POSTGRES_DB` уже после первого запуска, PostgreSQL продолжит использовать параметры, с которыми был инициализирован том. Для применения новых значений потребуется пересоздать том (`docker compose down -v`) либо сменить пароль/роль вручную.

## Публикация образов (опционально)

Образы можно опубликовать на Docker Hub:

```bash
docker login

# Укажите свой логин в .env: DOCKERHUB_USER=your-dockerhub-username
docker compose build
docker compose push
```

После публикации образы будут доступны как `your-dockerhub-username/items-api:latest` и `your-dockerhub-username/items-db:latest`. Их можно скачать и запустить без локальной сборки:

```bash
docker compose pull
docker compose up -d --no-build --wait
```

## Полезные команды

```bash
docker compose ps                 # статус и healthcheck контейнеров
docker compose logs -f api        # логи точки входа
docker compose logs -f db         # логи PostgreSQL
docker compose restart            # перезапустить оба контейнера
docker compose config             # проверить итоговый compose-файл
docker network inspect cloud-lab_backend
docker volume inspect cloud-lab_db_data
docker compose down               # остановить и удалить контейнеры, данные сохранить
docker compose down -v            # остановить и удалить всё вместе с томом БД
```

## Примечания

- Пароли в `docker-compose.yml` и `.env.example` — демонстрационные. Для реального использования задайте собственные значения в `.env` (файл добавлен в `.gitignore`).
- Порт PostgreSQL не публикуется на хост: БД доступна только контейнеру `api` по внутренней сети Docker.
- Если порт `8080` занят, задайте `API_PORT=8081` в `.env` и используйте `http://localhost:8081`.
- Если контейнер `api` не становится `healthy`, посмотрите логи: `docker compose logs api db`.
