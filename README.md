# approval-service

Backend-сервис для согласования контента перед публикацией.

## Возможности

- создание заявки на согласование;
- получение списка заявок внутри workspace;
- получение одной заявки;
- approve, reject и cancel;
- изоляция данных по workspace;
- идемпотентное создание через `Idempotency-Key`;
- audit log для успешных изменений;
- outbox-таблица для будущей событийной интеграции.

## Локальный запуск

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.migrate
uvicorn app.main:app --reload
```

Сервис будет доступен на `http://localhost:8000`.

## Docker

```bash
docker compose up --build
```

## Auth-заглушка

Каждый защищенный запрос должен передавать заголовки:

```http
X-Workspace-Id: wks_1
X-User-Id: usr_1
X-Actions: approval:read,approval:create,approval:decide,approval:cancel
```

`X-Workspace-Id` должен совпадать с `{workspace_id}` в URL. Действия:

- `approval:read` - чтение заявок;
- `approval:create` - создание заявки;
- `approval:decide` - approve/reject;
- `approval:cancel` - cancel.

## Примеры

Создание заявки:

```bash
curl -X POST http://localhost:8000/api/v1/workspaces/wks_1/approval-requests ^
  -H "Content-Type: application/json" ^
  -H "X-Workspace-Id: wks_1" ^
  -H "X-User-Id: usr_1" ^
  -H "X-Actions: approval:create" ^
  -H "Idempotency-Key: create-pub-123" ^
  -d "{\"sourceType\":\"publication\",\"sourceId\":\"pub_123\",\"title\":\"Instagram reel draft\",\"description\":\"Needs final approval\",\"reviewerUserIds\":[\"usr_1\",\"usr_2\"]}"
```

Approve:

```bash
curl -X POST http://localhost:8000/api/v1/workspaces/wks_1/approval-requests/{request_id}/approve ^
  -H "Content-Type: application/json" ^
  -H "X-Workspace-Id: wks_1" ^
  -H "X-User-Id: usr_1" ^
  -H "X-Actions: approval:decide" ^
  -d "{\"comment\":\"Approved\"}"
```

## Тесты

```bash
pytest
```

## API

- `GET /health`
- `GET /ready`
- `POST /api/v1/workspaces/{workspace_id}/approval-requests`
- `GET /api/v1/workspaces/{workspace_id}/approval-requests`
- `GET /api/v1/workspaces/{workspace_id}/approval-requests/{request_id}`
- `POST /api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/approve`
- `POST /api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/reject`
- `POST /api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/cancel`
