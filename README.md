# FastAPI Todo API

Учебный проект на FastAPI с двумя основными частями:

- CRUD для `Todo` с использованием PostgreSQL и SQLAlchemy
- аутентификация и авторизация через Basic Auth, JWT и RBAC

## Возможности

- `POST /todos` создает новый todo
- `GET /todos/{id}` возвращает todo по идентификатору
- `PUT /todos/{id}` обновляет todo
- `DELETE /todos/{id}` удаляет todo
- `POST /register` регистрирует нового пользователя
- `GET /login` использует Basic Auth
- `POST /login` выдает JWT-токен
- `GET /protected_resource` доступен только ролям `admin` и `user`
- CRUD для `/resources` защищен RBAC
- `/docs` и `/openapi.json` доступны только в режиме `DEV` и защищены Basic Auth
- для `/register` и `POST /login` включено ограничение частоты запросов

## Технологии

- FastAPI
- SQLAlchemy
- PostgreSQL
- psycopg
- passlib + bcrypt
- PyJWT
- slowapi

## Структура проекта

```text
kr3/
|-- app/
|   |-- __init__.py
|   |-- config.py
|   |-- db.py
|   |-- main.py
|   |-- models.py
|   `-- security.py
|-- .env.example
|-- .gitignore
|-- README.md
`-- requirements.txt
```

## Быстрый запуск

### 1. Создать виртуальное окружение

```powershell
python -m venv .venv
.\.venv\Scripts\activate
```

### 2. Установить зависимости

```powershell
pip install -r requirements.txt
```

### 3. Подготовить PostgreSQL

Создайте базу данных, например:

```sql
CREATE DATABASE fastapi_todos;
```

### 4. Заполнить `.env`

Скопируйте файл-пример:

```powershell
Copy-Item .env.example .env
```

По умолчанию используется такой URL подключения:

```env
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/fastapi_todos
```

Таблица `todos` создается автоматически при первом обращении к todo-эндпоинтам.

### 5. Запустить приложение

```powershell
uvicorn app.main:app --reload
```

После запуска приложение будет доступно по адресу:

```text
http://127.0.0.1:8000
```

## Переменные окружения

```env
MODE=DEV
DOCS_USER=docs
DOCS_PASSWORD=docs123
JWT_SECRET=super-secret-key-with-at-least-32-bytes
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/fastapi_todos
```

## Демонстрационные пользователи

Приложение создает трех пользователей в памяти:

- `admin / adminpass`
- `user / userpass`
- `guest / guestpass`

Права по ролям:

- `admin`: `create`, `read`, `update`, `delete`
- `user`: `read`, `update`
- `guest`: `read`

## Todo API

### Создание Todo

```http
POST /todos
Content-Type: application/json

{
  "title": "Buy groceries",
  "description": "Milk, eggs, bread"
}
```

Пример ответа:

```json
{
  "id": 1,
  "title": "Buy groceries",
  "description": "Milk, eggs, bread",
  "completed": false
}
```

### Получение Todo

```http
GET /todos/1
```

### Обновление Todo

```http
PUT /todos/1
Content-Type: application/json

{
  "title": "Buy groceries today",
  "description": "Milk, eggs, bread and cheese",
  "completed": true
}
```

### Удаление Todo

```http
DELETE /todos/1
```

Пример ответа:

```json
{
  "message": "Todo deleted"
}
```

## Аутентификация

### Регистрация

```bash
curl -X POST http://127.0.0.1:8000/register ^
  -H "Content-Type: application/json" ^
  -d "{\"username\":\"alice\",\"password\":\"qwerty123\",\"role\":\"user\"}"
```

### Вход через Basic Auth

```bash
curl -i -u user:userpass http://127.0.0.1:8000/login
```

### Вход через JWT

```bash
curl -X POST http://127.0.0.1:8000/login ^
  -H "Content-Type: application/json" ^
  -d "{\"username\":\"user\",\"password\":\"userpass\"}"
```

### Защищенный маршрут

```bash
curl http://127.0.0.1:8000/protected_resource ^
  -H "Authorization: Bearer <ACCESS_TOKEN>"
```

## Документация API

В режиме `DEV` Swagger защищен Basic Auth:

- `/docs`
- `/openapi.json`

Учетные данные для доступа берутся из:

- `DOCS_USER`
- `DOCS_PASSWORD`

В режиме `PROD` документация отключена.

## Примечания

- Пользователи и `/resources` хранятся в памяти приложения.
- Данные `Todo` хранятся в PostgreSQL.
- Для совместимости с `passlib 1.7.x` используется `bcrypt<5`.
- Для production-среды лучше вынести секреты в безопасное хранилище и добавить миграции базы данных.
