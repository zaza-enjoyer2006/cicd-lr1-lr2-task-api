# ЛР4. Task API у Kubernetes

Односторінковий клієнт керує завданнями через існуючий контракт `/api/tasks`. Traefik передає `/` до Nginx і `/api` до FastAPI зі збереженням шляху. SQLAlchemy працює з PostgreSQL 16, а Pod PostgreSQL монтує PVC. Alembic запускається в окремому Job. Job очікує SQL-з'єднання, а init-контейнер API чекає на потрібну ревізію Alembic. Readiness API контролює стан БД і після запуску.

## Локальні тести

```powershell
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

Модульні тести ізолюють кожний сценарій у SQLite, застосовуючи ту саму міграцію. Kubernetes-перевірка використовує PostgreSQL. Для запуску backend поза Kubernetes налаштуйте `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` або `DATABASE_URL` у форматі SQLAlchemy `postgresql+psycopg://...`, виконайте `python migrate.py upgrade` і запустіть `uvicorn task_api:app --port 8000`. OpenAPI і Swagger лишаються доступними на backend через `/openapi.json` і `/docs`, наприклад через Service port-forward.

## Збірка, Helm і kind

Потрібні Docker з Linux-контейнерами, kind, Kubernetes 1.27+, kubectl, Helm 3 і доступ до реєстрів. Команди розраховано на окремий кластер `cicd-lr45`. У Git Bash можна запустити автоматичну демонстрацію через `mkdir -p evidence && bash scripts/lr4-deploy.sh`.

```powershell
kind create cluster --name cicd-lr45
kubectl config use-context kind-cicd-lr45
$repo = "zazaenjoyer/cicd-lr1-lr2-task-api"
docker build --provenance=false -t "${repo}:local" .
docker build --provenance=false -t "${repo}-frontend:local" frontend
docker build --provenance=false -f Dockerfile.migration -t "${repo}-migration:local" .
kind load docker-image "${repo}:local" "${repo}-frontend:local" "${repo}-migration:local" --name cicd-lr45
helm upgrade --install traefik traefik --repo https://traefik.github.io/charts --version 37.1.1 -n traefik --create-namespace --set service.type=ClusterIP --wait
helm lint k8s --strict
helm template tasks k8s -n demo
helm package k8s --destination dist
helm upgrade --install tasks dist/task-webapp-0.1.0.tgz -n demo --create-namespace --wait --wait-for-jobs --timeout 5m
helm list -n demo
kubectl -n demo get pods,svc,statefulset,pvc,job,ingress
kubectl get pv
kubectl -n demo logs -l app.kubernetes.io/component=migration -c alembic
kubectl -n traefik port-forward svc/traefik 18080:80
```

Відкрийте `http://127.0.0.1:18080/` у браузері. Створіть завдання, відредагуйте його, перезавантажте сторінку та перевірте запис. За потреби перевірте SQL через `kubectl -n demo exec tasks-postgres-0 -- psql -X -U tasks -d tasks -c 'TABLE tasks'`. Перезапустіть `deployment/tasks-backend` і дочекайтеся `kubectl -n demo rollout status deployment/tasks-backend`, після чого ще раз відкрийте список. Видаліть тестове завдання через клієнт. Скрипт `scripts/browser_crud.py` виконує той самий сценарій за допомогою Chromium: `python -m pip install playwright==1.56.0`, `python -m playwright install chromium`, `python scripts/browser_crud.py http://127.0.0.1:18080 evidence`.

## Конфігурація

Потрібен стандартний StorageClass або `postgres.storageClassName` для вибору іншого. Для окремого середовища створіть власний Secret із ключем `password` і вкажіть його ім'я через `postgres.existingSecret`. Значення `local-demo-only` використовується лише в локальній демонстрації. Зміна пароля Secret для вже ініціалізованого PVC потребує відповідної зміни пароля ролі PostgreSQL. Опційно задайте `ingress.host`, `ingress.className` та `imagePullSecrets` для приватного реєстру.

GitHub Actions тестує API, збирає три образи, пакує Helm Chart в артефакт `task-webapp-chart` та запускає демонстрацію в kind. Публікація до Docker Hub використовує `DOCKERHUB_USERNAME` і `DOCKERHUB_TOKEN`. Якщо їх немає, workflow зберігає образи в `task-images-<SHA>`. Для встановлення образів із реєстру задайте `backend.image.tag`, `frontend.image.tag` і `migration.image.tag` рівними SHA коміту.

## ЛР5. Резервне копіювання

Див. [інструкцію ЛР5](backup/README.md) та демонстраційний сценарій scripts/lr5-verify.sh.
