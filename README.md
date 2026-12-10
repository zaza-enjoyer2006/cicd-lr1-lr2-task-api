# Task API

Навчальний REST API для списку завдань. Python 3.12, FastAPI, Pydantic та Uvicorn. Сервіс зберігає `id`, `title` і `done` в пам’яті процесу. Перезапуск сервісу очищає список.

## Локальний запуск

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m uvicorn task_api:app --port 8000
```

## Docker

```powershell
docker build -t task-api:local .
docker run --rm -p 127.0.0.1:8000:8000 task-api:local
```

Swagger UI доступний на http://127.0.0.1:8000/docs, OpenAPI JSON на http://127.0.0.1:8000/openapi.json.

| Метод | Маршрут | Успішна відповідь |
| --- | --- | --- |
| GET | /api/tasks | 200, масив завдань |
| POST | /api/tasks | 201, завдання та заголовок Location |
| GET | /api/tasks/{task_id} | 200, завдання |
| PUT | /api/tasks/{task_id} | 200, замінене завдання |
| DELETE | /api/tasks/{task_id} | 204, порожнє тіло |

Для POST і PUT передайте JSON на зразок `{"title":"Перевірити CI","done":false}`. Відсутній запис повертає 404, некоректні вхідні дані дають 422.

## CI

GitHub Actions запускає тести і передає збирання образу до reusable workflow. Гілка `main` публікує `zazaenjoyer/cicd-lr1-lr2-task-api:latest` з обліковими даними `DOCKERHUB_USERNAME` і `DOCKERHUB_TOKEN`. Інші підтримувані гілки завантажують архів як артефакт. Розпакований `task-api.tar` можна імпортувати командою `docker load -i task-api.tar`.

Конфігурація `azure-pipelines.yml` використовує service connection `dockerhub-connection`. Інтеграція Azure DevOps для цієї роботи очікує відновлення доступу.

Гілка feature/openapi-examples показує приклад запиту в схемі TaskInput у Swagger UI.
