# Task Tracker API

Учебный REST-сервис личных задач: регистрация по email, аутентификация по JWT, получение профиля и CRUD задач. Пользователь работает только со своими задачами. Интерфейс не требуется: API можно проверить в Swagger UI.

## Технологии

- **Python 3.12+**, FastAPI, Uvicorn, Pydantic;
- **PostgreSQL 16**, SQLAlchemy 2, драйвер psycopg 3;
- **Argon2id** (argon2-cffi) для паролей, PyJWT для access token;
- pytest и HTTPX (FastAPI TestClient) для автоматизированных тестов.

## 1. Подготовка проекта

Требуются Python 3.12 или новее и PostgreSQL. Для простого локального запуска PostgreSQL можно использовать Docker Desktop с Docker Compose.

В корне репозитория выполните команды.

**Windows PowerShell:**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Если установлен только Python 3.13, используйте `py -3.13`. Если PowerShell запрещает активацию окружения, вызывайте `.\.venv\Scripts\python.exe` вместо `python` (активировать окружение необязательно).

**Linux/macOS:**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Используйте соответствующую команду Python, если установлена более новая версия.

## 2. Переменные окружения

Сгенерируйте два разных случайных значения (по одному для пароля PostgreSQL и JWT):

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Откройте `.env` и установите параметры. Сгенерированный пароль PostgreSQL нужно указать в `POSTGRES_PASSWORD`, `DATABASE_URL` и `TEST_DATABASE_URL` вместо `replace_me`. Второе значение вставьте в `JWT_SECRET` вместо примера.

| Переменная | Назначение |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Настройки контейнера PostgreSQL |
| `DATABASE_URL` | Строка подключения SQLAlchemy. Формат: `postgresql+psycopg://user:password@host:port/dbname` |
| `JWT_SECRET` | Секрет HS256, минимум 32 байта. Сгенерируйте независимо от пароля БД. |
| `JWT_ALGORITHM` | Допустимый серверный алгоритм: `HS256` |
| `ACCESS_TOKEN_MINUTES` | Срок действия токена, по умолчанию 30 минут (от 1 до 1440) |
| `TEST_DATABASE_URL` | PostgreSQL для тестов. Допустима та же локальная БД: каждый тест создаёт отдельную случайную схему. Для CI и обычной работы рекомендуется отдельная тестовая БД. |

Не коммитьте `.env`. Файл `.env.example` содержит только образцы, не действующие ключи. Если пароль содержит спецсимволы URL, его нужно URL-кодировать в строке подключения.

## 3. PostgreSQL и инициализация базы данных

### Вариант A — Docker Compose

Запустите Docker Desktop или иной Docker-демон, затем:

```bash
docker compose up -d --wait db
python -m scripts.init_db
```

Если ваша версия Compose не поддерживает `--wait`, используйте `docker compose up -d db`, дождитесь состояния `healthy` в `docker compose ps`, затем выполните инициализацию.

Контейнер доступен локально через `127.0.0.1:5432`. Инициализационный скрипт SQLAlchemy создаёт `users`, `tasks`, уникальное ограничение email, внешний ключ и проверки полей. Повторный запуск безопасен для неизменной схемы; `create_all` не заменяет полноценные миграции при будущих изменениях модели.

Данные хранятся в именованном Docker-томе `pgdata`. Команда `docker compose down` останавливает контейнер и сохраняет том. Не используйте `docker compose down -v`, если хотите сохранить данные. Переменные `POSTGRES_*` задают пароль и имя БД при первом создании тома; изменение файла `.env` не меняет пароль существующего пользователя БД.

### Вариант B — установленный PostgreSQL

Создайте пользователя и базу с помощью pgAdmin или SQL-консоли PostgreSQL, например (замените пароль на своё значение):

```sql
CREATE ROLE task_tracker LOGIN PASSWORD 'replace-with-your-generated-db-password';
CREATE DATABASE task_tracker OWNER task_tracker;
```

Настройте `DATABASE_URL` и `TEST_DATABASE_URL` в `.env`, проверьте, что роль имеет право создавать схемы в тестовой базе. Затем выполните `python -m scripts.init_db`. Docker в этом варианте не нужен. Для отдельной тестовой базы можно создать `CREATE DATABASE task_tracker_test OWNER task_tracker;` и изменить только `TEST_DATABASE_URL`.

## 4. Запуск сервиса

```bash
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Swagger UI: <http://127.0.0.1:8000/docs>
- OpenAPI JSON: <http://127.0.0.1:8000/openapi.json>
- ReDoc: <http://127.0.0.1:8000/redoc>

В Swagger откройте `POST /auth/register`, нажмите **Try it out**, отправьте email и пароль. Затем выполните `POST /auth/login`, скопируйте `access_token`, нажмите **Authorize** и вставьте сам токен (без слова `Bearer`). После авторизации доступны `/users/me` и операции с задачами. При использовании curl или Postman задайте полный заголовок `Authorization: Bearer <token>`.

## 5. Контракт API

| Метод | Маршрут | Доступ | Основные ответы |
|---|---|---|---|
| POST | `/auth/register` | Публичный | 201, 409, 422 |
| POST | `/auth/login` | Публичный | 200, 401, 422 |
| GET | `/users/me` | Bearer | 200, 401 |
| POST | `/tasks` | Bearer | 201, 401, 422 |
| GET | `/tasks` | Bearer | 200, 401 |
| GET | `/tasks/{task_id}` | Bearer | 200, 401, 404, 422 |
| PATCH | `/tasks/{task_id}` | Bearer | 200, 401, 404, 422 |
| DELETE | `/tasks/{task_id}` | Bearer | 204, 401, 404, 422 |

Правила валидации:

- UUID — идентификаторы пользователей и задач. Некорректный формат идентификатора возвращает 422.
- Email проверяется на корректность, приводится к единому регистру; уникальность гарантируется БД. Пароль при регистрации — 8–128 символов.
- `title` — 1–200 символов после удаления пробелов по краям; `description` — необязательная строка длиной до 10 000 символов; `status` — `new`, `in_progress` или `done` (по умолчанию `new`).
- `PATCH` меняет только переданные поля; пустой объект, `null` для `title`/`status` и неизвестные поля запрещены. `description: null` очищает описание.
- Клиент не может передать `owner_id` в запросах создания или изменения. Сервер определяет владельца по токену.
- Чужая задача и отсутствующая задача не различаются по ответу: в обоих случаях 404. Удаление возвращает пустое тело и 204.

Пример единого формата ошибки (неверные учётные данные или токен, HTTP 401):

```json
{
  "error": {
    "code": "unauthorized",
    "message": "Invalid or missing credentials"
  }
}
```

При 401 также передаётся `WWW-Authenticate: Bearer`. Ошибки валидации возвращают 422 и код `validation_error`, конфликт email — 409 и `email_conflict`, неизвестный объект — 404 и `not_found`. Необработанные исключения возвращают 500 без SQL, стека или секретов. Для демонстрационной версии сообщения намеренно краткие и не возвращают исходные входные данные.

## 6. Примеры запросов

Регистрация:

```text
POST /auth/register
{
  "email": "student@example.com",
  "password": "StrongPass123!"
}
```

Вход: `POST /auth/login` с тем же JSON. Ответ содержит `access_token` и `token_type: "bearer"`. При создании и получении профиля пароль и его хеш не возвращаются.

Пример полного сценария в PowerShell после запуска сервиса:

```powershell
$base = 'http://127.0.0.1:8000'
$credentials = @{email='student@example.com'; password='StrongPass123!'} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$base/auth/register" -ContentType 'application/json' -Body $credentials
$login = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -ContentType 'application/json' -Body $credentials
$headers = @{Authorization="Bearer $($login.access_token)"}
Invoke-RestMethod -Method Get -Uri "$base/users/me" -Headers $headers
$body = @{title='Prepare project'; description='Check API and tests'; status='in_progress'} | ConvertTo-Json
$task = Invoke-RestMethod -Method Post -Uri "$base/tasks" -Headers $headers -ContentType 'application/json' -Body $body
Invoke-RestMethod -Method Get -Uri "$base/tasks" -Headers $headers
Invoke-RestMethod -Method Get -Uri "$base/tasks/$($task.id)" -Headers $headers
Invoke-RestMethod -Method Patch -Uri "$base/tasks/$($task.id)" -Headers $headers -ContentType 'application/json' -Body '{"status":"done"}'
Invoke-RestMethod -Method Delete -Uri "$base/tasks/$($task.id)" -Headers $headers
```

Для повторного запуска примера используйте новый email либо пропустите уже выполненную регистрацию.

## 7. Автоматизированные тесты

Запустите PostgreSQL и настройте `TEST_DATABASE_URL` в `.env` (как описано выше). Затем выполните:

```bash
python -m pytest -q
```

Интеграционные тесты создают уникальную временную схему PostgreSQL для каждого теста, проверяют реальные SQL-запросы и удаляют только собственную схему после завершения. Если PostgreSQL недоступен, тесты завершаются ошибкой, а не выдаются за пройденные.

Проверяются регистрация и хранение Argon2id-хешей, соли, конфликты email, вход и профиль, неверный пароль, отсутствие токена для всех защищённых операций, повреждённая подпись, истечение срока, неправильный/отсутствующий `sub`, отсутствие `exp`, `alg=none`, некорректные схемы авторизации, весь CRUD, валидация, изоляция двух пользователей и сохранение данных между независимыми экземплярами приложения. Дополнительные тесты без обращения к БД проверяют хеширование, секрет JWT и OpenAPI. Для них можно выполнить `python -m pytest tests/test_security.py -q`.

В `.github/workflows/tests.yml` добавлен запуск тестов в GitHub Actions с временным PostgreSQL. Учётные данные CI — одноразовые значения контейнера для тестов, не реальные секреты.

**Статус первоначальной проверки:** выполнены синтаксическая проверка Python-файлов и проверка YAML. Запустить pytest с PostgreSQL в среде генерации проекта не удалось: сервер Docker был недоступен, установка сторонних Python-зависимостей не завершилась. Перед сдачей обязательно выполните тесты по инструкции выше или проверьте результат GitHub Actions. Успешный результат интеграционных тестов пока не подтверждён.

**Ручная проверка изоляции и сохранения:** зарегистрируйте A и B, получите их токены, создайте задачу под A. Под B список не должен содержать задачу A, а GET/PATCH/DELETE по ID задачи A должны дать 404. Под A исходная задача по-прежнему доступна. Остановите Uvicorn и `docker compose down`; затем перезапустите контейнер и API (не удаляйте Docker-том), войдите под A и проверьте сохранение задачи.

## 8. Архитектура и основные решения

```text
app/
  main.py           FastAPI, подключение маршрутов и обработчиков ошибок
  api/              HTTP-маршруты auth, users, tasks
  models.py         User и Task: ORM и ограничения PostgreSQL
  schemas.py        Валидация запросов и безопасные модели ответов
  services.py       Регистрация, проверка пароля, запросы CRUD с owner_id
  security.py       Argon2id и создание/проверка JWT
  dependencies.py   Bearer token и текущий пользователь
  database.py       Подключение и жизненный цикл сессии SQLAlchemy
  config.py         Настройки окружения
  errors.py         Единая структура ошибок
scripts/init_db.py  Создание схемы PostgreSQL
tests/              Интеграционные и модульные тесты
```

Связь данных: `users.id (1) -> tasks.owner_id (N)`. Email имеет уникальное ограничение, `owner_id` — внешний ключ и индекс. Время создаёт БД (`TIMESTAMP WITH TIME ZONE`), `updated_at` меняется при SQL-обновлении задачи.

### Как работает безопасность

1. Регистрация нормализует email, Argon2id генерирует случайную соль и хеш. БД получает только строку хеша. Два одинаковых пароля дают разные хеши благодаря случайной соли.
2. При входе сервер ищет пользователя и вызывает `verify`. Проверять пароль сравнением двух новых хешей нельзя: их соли отличаются. Для отсутствующего email выполняется проверка с фиктивным хешем, чтобы уменьшить разницу времени ответа.
3. Успешный вход создаёт подписанный JWT. `sub` — UUID пользователя строкой, `iat` — время выпуска, `exp` — время истечения. Пароль, хеш и секрет в JWT не помещаются.
4. Зависимость `get_current_user` получает Bearer token, проверяет подпись с заданным сервером HS256, наличие и корректность claims, срок действия и существование пользователя в БД. Алгоритм не выбирается из недоверенного заголовка токена.
5. Аутентификация определяет личность, авторизация — доступ к конкретному объекту. Создание использует ID текущего пользователя; список фильтруется по `owner_id`; чтение, обновление и удаление сначала ищут задачу по обоим условиям `id` и `owner_id`.

JWT подписан, но payload не является секретным или зашифрованным. В реальном развёртывании необходимо HTTPS; здесь HTTP слушает только локальный интерфейс. Проект учебный: refresh token, отзыв токенов, ограничение частоты запросов, полноценная миграционная история и эксплуатационный мониторинг не реализованы.

## 9. Публикация и сдача

Создайте пустой публичный репозиторий `task-tracker` в своём GitHub. Если вы не получили проект как уже инициализированный Git-репозиторий, выполните:

```bash
git init -b main
git add .
git status
git commit -m "Complete Task Tracker API"
```

Проверьте, что `.env`, `.venv`, кеши и персональные сведения не входят в коммит. Затем добавьте адрес своего пустого репозитория (замените USERNAME):

```bash
git remote add origin https://github.com/USERNAME/task-tracker.git
git push -u origin main
git rev-parse HEAD
```

В форму сдачи вставьте публичную ссылку и выведенный идентификатор последнего коммита. Проверьте доступность репозитория и успешный результат workflow Tests на GitHub.

## Использование ИИ

ChatGPT использовался при подготовке начального варианта кода, тестов и документации. Роль студента — проработка, настройка, изучение, и проверка проекта, включая понимание механизмов Argon2id, JWT и разграничения доступа.

При подготовке реализации использованы официальные справочные материалы:

- [FastAPI — JWT and password hashing](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- [Argon2-cffi — How to Hash a Password](https://argon2-cffi.readthedocs.io/en/stable/howto.html)
- [PyJWT — API Reference](https://pyjwt.readthedocs.io/en/2.10.0/api.html)
