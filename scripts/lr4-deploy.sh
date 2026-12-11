#!/usr/bin/env bash
set -euo pipefail

cluster=${KIND_CLUSTER_NAME:-cicd-lr45}
repository=zazaenjoyer/cicd-lr1-lr2-task-api
tag=local
mkdir -p "${EVIDENCE_DIR:-evidence}"
api=http://127.0.0.1:18080/api

docker version --format 'Client={{.Client.Version}} Server={{.Server.Version}}'
kind version
helm version --short
if ! kind get clusters | grep -Fxq "$cluster"; then
  kind create cluster --name "$cluster" --wait 120s
fi
kubectl config use-context "kind-$cluster"
kubectl version
docker build --provenance=false -t "$repository:$tag" .
docker build --provenance=false -t "$repository-frontend:$tag" frontend
docker build --provenance=false -f Dockerfile.migration -t "$repository-migration:$tag" .
kind load docker-image "$repository:$tag" "$repository-frontend:$tag" "$repository-migration:$tag" --name "$cluster"

helm repo add traefik https://traefik.github.io/charts --force-update
helm upgrade --install traefik traefik/traefik --version 37.1.1 -n traefik --create-namespace \
  --set service.type=ClusterIP --wait --timeout 5m
kubectl get ingressclass traefik
helm lint k8s --strict
helm template tasks k8s -n demo > "${EVIDENCE_DIR:-evidence}/lr4-rendered.yaml"
helm package k8s --destination "${EVIDENCE_DIR:-evidence}"
helm upgrade --install tasks k8s -n demo --create-namespace --wait --wait-for-jobs --timeout 5m
helm list -n demo
kubectl -n demo get pods,svc,statefulset,pvc,job,ingress
kubectl get pv
migration_job=$(kubectl -n demo get job -l app.kubernetes.io/component=migration -o jsonpath='{.items[0].metadata.name}')
kubectl -n demo logs "job/$migration_job" -c alembic
kubectl -n demo exec tasks-postgres-0 -- psql -X -U tasks -d tasks -c 'SELECT version_num FROM alembic_version'

kubectl -n traefik port-forward svc/traefik 18080:80 > "${EVIDENCE_DIR:-evidence}/lr4-port-forward.log" 2>&1 &
forward_pid=$!
trap 'kill "$forward_pid" 2>/dev/null || true' EXIT
curl --retry 20 --retry-delay 1 --retry-all-errors -fsS "$api/health"
curl -fsS http://127.0.0.1:18080/ | grep -F '<title>Список завдань</title>'
task=$(curl -fsS -H 'Content-Type: application/json' -d '{"title":"LR4 PostgreSQL persistence"}' "$api/tasks")
printf 'Created through Ingress: %s\n' "$task"
id=$(python -c 'import json,sys; print(json.load(sys.stdin)["id"])' <<<"$task")
curl -fsS -X PUT -H 'Content-Type: application/json' -d '{"title":"LR4 PostgreSQL persistence","done":true}' "$api/tasks/$id"
kubectl -n demo exec tasks-postgres-0 -- psql -X -U tasks -d tasks -c "SELECT id, title, done FROM tasks WHERE id=$id"
kubectl -n demo rollout restart deployment/tasks-backend
kubectl -n demo rollout status deployment/tasks-backend --timeout=120s
curl --retry 20 --retry-delay 1 --retry-all-errors -fsS "$api/tasks/$id" | grep -F '"done":true'
echo "Task $id persisted after backend restart."
kubectl -n demo delete pod tasks-postgres-0 --timeout=120s
kubectl -n demo wait --for=condition=Ready pod/tasks-postgres-0 --timeout=120s
kubectl -n demo rollout status statefulset/tasks-postgres --timeout=120s
curl --retry 20 --retry-delay 1 --retry-all-errors -fsS "$api/tasks/$id" | grep -F '"done":true'
echo "Task $id persisted after PostgreSQL restart."
curl -fsS -X DELETE "$api/tasks/$id"
test "$(curl -sS -o /dev/null -w '%{http_code}' "$api/tasks/$id")" = 404
echo 'CRUD through Ingress verified, including 404 after DELETE.'
