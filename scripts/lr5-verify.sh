#!/usr/bin/env bash
set -euo pipefail

cluster=${KIND_CLUSTER_NAME:-cicd-lr45}
test "$(kubectl config current-context)" = "kind-$cluster"
k=(kubectl -n demo)
name=users-db-backup
controller=databasebackup-controller
sa=system:serviceaccount:demo:$controller
suffix="$(date -u +%Y%m%d%H%M%S)-$RANDOM"
job="backup-manual-$suffix"
restore_db="backup_restore_${suffix//-/_}"
marker="LR5 control record $suffix"

docker build --provenance=false -t "$controller:local" backup
kind load docker-image "$controller:local" --name "$cluster"
kubectl apply -f backup/resources.yaml
python backup/create_connection_secret.py
kubectl apply -f backup/databasebackup-crd.yaml
kubectl wait --for=condition=Established crd/databasebackups.backup.example.com --timeout=60s

if invalid=$(kubectl create --dry-run=server -f backup/databasebackup-invalid.yaml 2>&1); then
  echo "Invalid resource was accepted" >&2
  exit 1
fi
printf '%s\n' "$invalid"
grep -F 'spec.schedule' <<<"$invalid"

kubectl apply -f backup/databasebackup.yaml
kubectl apply -f backup/rbac.yaml -f backup/deployment.yaml
"${k[@]}" rollout status "deployment/$controller" --timeout=120s
"${k[@]}" get databasebackups.backup.example.com

wait_field() {
  local field=$1 expected=$2
  for attempt in {1..45}; do
    local value
    value=$("${k[@]}" get cronjob "$name" --ignore-not-found -o "jsonpath=$field")
    if [[ "$value" == "$expected" ]]; then return; fi
    sleep 1
  done
  echo "CronJob $field did not become $expected" >&2
  return 1
}

wait_field '{.spec.schedule}' '0 2 * * *'
owner=$("${k[@]}" get databasebackup "$name" -o jsonpath='{.metadata.uid}')
wait_field '{.metadata.ownerReferences[0].uid}' "$owner"
before=$("${k[@]}" get cronjob "$name" -o jsonpath='{.metadata.uid}')
"${k[@]}" patch databasebackup "$name" --type=merge -p '{"spec":{"schedule":"15 3 * * *"}}'
wait_field '{.spec.schedule}' '15 3 * * *'
test "$before" = "$("${k[@]}" get cronjob "$name" -o jsonpath='{.metadata.uid}')"
echo "1. Schedule changed from 0 2 * * * to 15 3 * * * (same CronJob UID $before)."

"${k[@]}" delete cronjob "$name" --timeout=60s
wait_field '{.spec.schedule}' '15 3 * * *'
after=$("${k[@]}" get cronjob "$name" -o jsonpath='{.metadata.uid}')
test "$before" != "$after"
wait_field '{.metadata.ownerReferences[0].uid}' "$owner"
echo "2. CronJob was recreated with UID $after and the same DatabaseBackup owner."

"${k[@]}" exec tasks-postgres-0 -- psql -X -v ON_ERROR_STOP=1 -U tasks -d tasks \
  -c "INSERT INTO tasks (title, done) VALUES ('$marker', false) RETURNING id, title;"
"${k[@]}" create job "$job" --from="cronjob/$name"
"${k[@]}" wait --for=condition=complete "job/$job" --timeout=150s
backup_log=$("${k[@]}" logs "job/$job")
printf '%s\n' "$backup_log"
archive=$(sed -n 's/^Backup saved: \(\/backups\/.*\.dump\)$/\1/p' <<<"$backup_log")
[[ -n "$archive" ]]
"${k[@]}" get pvc postgres-backups

kubectl apply -f backup/restore-pod.yaml
"${k[@]}" wait --for=condition=Ready pod/backup-inspector --timeout=120s
"${k[@]}" exec backup-inspector -- pg_restore --list "$archive"
"${k[@]}" exec backup-inspector -- createdb "$restore_db"
"${k[@]}" exec backup-inspector -- pg_restore --exit-on-error --no-owner --no-privileges --dbname="$restore_db" "$archive"
restored=$("${k[@]}" exec backup-inspector -- psql -X -v ON_ERROR_STOP=1 -tA -d "$restore_db" \
  -c "SELECT title FROM tasks WHERE title = '$marker';")
test "$restored" = "$marker"
echo "3. Restored DB $restore_db contains the control record: $restored"

list_backup=$("${k[@]}" auth can-i list databasebackups.backup.example.com --as="$sa")
create_cron=$("${k[@]}" auth can-i create cronjobs.batch --as="$sa")
list_secrets=$("${k[@]}" auth can-i list secrets --as="$sa" || true)
echo "4. RBAC: list databasebackups=$list_backup; create cronjobs=$create_cron; list secrets=$list_secrets"
test "$list_backup/$create_cron/$list_secrets" = yes/yes/no
"${k[@]}" logs "deployment/$controller"
kubectl apply -f backup/databasebackup.yaml
