# ЛР5. Резервне копіювання PostgreSQL

`DatabaseBackup` узгоджує параметри резервного копіювання з CronJob. Власний Python-контролер створює та оновлює CronJob, вбудований контролер CronJob створює Job, а контролер Job запускає Pod. Контейнер PostgreSQL 16 виконує `pg_dump -Fc` у тимчасовий файл і після успіху перейменовує його в унікальний архів у PVC.

## Підготовка і автоматична демонстрація

Розгорніть ЛР4 у кластері `cicd-lr45` з release `tasks` у просторі імен `demo`. Для автоматичного сценарію виконайте з кореня проєкту

```bash
bash scripts/lr4-deploy.sh
bash scripts/lr5-verify.sh
```

Сценарій перевіряє поточний context kind, збирає і завантажує образ, створює CRD, контролер, RBAC та PVC. Далі перевіряє відхилення CR без `schedule`, оновлення UID і розкладу CronJob, відновлення видаленого CronJob, `pg_dump`, відновлення в окрему БД і відповіді `yes/yes/no` для RBAC. Контрольний запис, архів і тестова база лишаються доступними для перевірки. Назва тестової БД починається з `backup_restore_`.

## Ручна демонстрація

```powershell
kubectl config use-context kind-cicd-lr45
docker build --provenance=false -t databasebackup-controller:local backup
kind load docker-image databasebackup-controller:local --name cicd-lr45
kubectl apply -f backup/resources.yaml
python backup/create_connection_secret.py
kubectl apply -f backup/databasebackup-crd.yaml
kubectl wait --for=condition=Established crd/databasebackups.backup.example.com --timeout=60s
kubectl create --dry-run=server -f backup/databasebackup-invalid.yaml
kubectl apply -f backup/databasebackup.yaml -f backup/rbac.yaml -f backup/deployment.yaml
kubectl -n demo rollout status deployment/databasebackup-controller
kubectl -n demo get databasebackup,cronjob
kubectl -n demo get cronjob users-db-backup -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,SCHEDULE:.spec.schedule'
kubectl -n demo edit databasebackup users-db-backup
kubectl -n demo get cronjob users-db-backup -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,SCHEDULE:.spec.schedule'
kubectl -n demo delete cronjob users-db-backup
kubectl -n demo get databasebackup,cronjob
kubectl -n demo logs deployment/databasebackup-controller
```

Після видалення дочекайтеся чергового LIST, до 15 секунд за нормальної відповіді API. Для демонстрації додайте контрольне завдання через клієнт ЛР4 або через SQL.

```powershell
kubectl -n demo exec tasks-postgres-0 -- psql -X -U tasks -d tasks -c "INSERT INTO tasks (title,done) VALUES ('LR5 restore demo',false);"
kubectl -n demo create job backup-manual --from=cronjob/users-db-backup
kubectl -n demo wait --for=condition=complete job/backup-manual --timeout=150s
kubectl -n demo logs job/backup-manual
kubectl -n demo get pvc postgres-backups
kubectl apply -f backup/restore-pod.yaml
kubectl -n demo wait --for=condition=Ready pod/backup-inspector --timeout=120s
```

Запишіть шлях з рядка `Backup saved` у `$archive`. Вкажіть свіжу назву `$restoreDb` для порожньої БД.

```powershell
$restoreDb = "backup_restore_" + (Get-Date -Format yyyyMMddHHmmss)
kubectl -n demo exec backup-inspector -- pg_restore --list $archive
kubectl -n demo exec backup-inspector -- createdb $restoreDb
kubectl -n demo exec backup-inspector -- pg_restore --exit-on-error --no-owner --no-privileges --dbname=$restoreDb $archive
kubectl -n demo exec backup-inspector -- psql -X -v ON_ERROR_STOP=1 -d $restoreDb -c "SELECT title FROM tasks WHERE title = 'LR5 restore demo';"
$sa = "system:serviceaccount:demo:databasebackup-controller"
kubectl -n demo auth can-i list databasebackups.backup.example.com --as=$sa
kubectl -n demo auth can-i create cronjobs.batch --as=$sa
kubectl -n demo auth can-i list secrets --as=$sa
```

Для ручного сценарію виконавець має право impersonation. Контролер використовує тільки `get,list,watch` для DatabaseBackup і `get,create,update` для CronJob. `update` замінює ресурс з його поточним `resourceVersion`. Цей механізм відхиляє застарілі оновлення. Власник перевіряється за UID. Ім'я Secret передається в Pod. Адміністратор створює Secret поза контролером за допомогою `create_connection_secret.py`, який бере пароль із Secret ЛР4. Для нестандартної конфігурації див. `python backup/create_connection_secret.py --help`.

На окремому тестовому сервері `createdb` потребує права створення БД. У демо це початкова роль PostgreSQL з офіційного образу. Налаштуйте окремі облікові записи для отримання дампа та відновлення в робочому середовищі. PVC для архівів потребує моніторингу обсягу. У демонстрації файли зберігаються для перевірки.
