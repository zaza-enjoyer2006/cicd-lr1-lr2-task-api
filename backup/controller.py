"""Reconcile DatabaseBackup objects into namespace-local CronJobs."""

import logging
import os
import time

from kubernetes import client, config, watch
from kubernetes.client.exceptions import ApiException
from urllib3.exceptions import HTTPError


GROUP = "backup.example.com"
VERSION = "v1alpha1"
PLURAL = "databasebackups"
LOG = logging.getLogger(__name__)
API_TIMEOUT = (5, 15)
WATCH_SECONDS = 15
DUMP_COMMAND = """set -eu
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
temp=$(mktemp "/backups/.backup-${stamp}-XXXXXXXXXX")
trap 'rm -f -- "$temp"' EXIT
trap 'exit 1' HUP INT TERM
final="/backups/${temp##*/.}.dump"
pg_dump -Fc --file="$temp"
mv -- "$temp" "$final"
printf 'Backup saved: %s\\n' "$final"
"""


def desired_cronjob(backup, image):
    metadata = backup["metadata"]
    spec = backup["spec"]
    return {
        "apiVersion": "batch/v1",
        "kind": "CronJob",
        "metadata": {
            "name": metadata["name"],
            "namespace": metadata["namespace"],
            "ownerReferences": [{
                "apiVersion": f"{GROUP}/{VERSION}",
                "kind": "DatabaseBackup",
                "name": metadata["name"],
                "uid": metadata["uid"],
                "controller": True,
            }],
        },
        "spec": {
            "schedule": spec["schedule"],
            "timeZone": spec.get("timeZone", "Etc/UTC"),
            "concurrencyPolicy": "Forbid",
            "jobTemplate": {
                "spec": {
                    "backoffLimit": 1,
                    "activeDeadlineSeconds": 600,
                    "template": {
                        "spec": {
                            "restartPolicy": "Never",
                            "automountServiceAccountToken": False,
                            "securityContext": {"runAsUser": 70, "runAsGroup": 70, "fsGroup": 70},
                            "containers": [{
                                "name": "pg-dump",
                                "image": image,
                                "command": ["/bin/sh", "-ec", DUMP_COMMAND],
                                "envFrom": [{"secretRef": {"name": spec["connectionSecretName"]}}],
                                "volumeMounts": [{"name": "archives", "mountPath": "/backups"}],
                            }],
                            "volumes": [{
                                "name": "archives",
                                "persistentVolumeClaim": {"claimName": spec["backupPVCName"]},
                            }],
                        },
                    },
                },
            },
        },
    }


def contains_managed_fields(current, desired):
    """Allow extra fields defaulted by the Kubernetes API."""
    if isinstance(desired, dict):
        return isinstance(current, dict) and all(
            contains_managed_fields(current.get(key), value) for key, value in desired.items()
        )
    if isinstance(desired, list):
        return isinstance(current, list) and len(current) == len(desired) and all(
            contains_managed_fields(item, expected) for item, expected in zip(current, desired)
        )
    return current == desired


def reconcile(batch, api_client, backup, image):
    if backup["metadata"].get("deletionTimestamp"):
        return
    desired = desired_cronjob(backup, image)
    name = desired["metadata"]["name"]
    namespace = desired["metadata"]["namespace"]
    owner = desired["metadata"]["ownerReferences"][0]

    try:
        job = batch.read_namespaced_cron_job(name, namespace, _request_timeout=API_TIMEOUT)
    except ApiException as error:
        if error.status != 404:
            raise
        batch.create_namespaced_cron_job(namespace, desired, _request_timeout=API_TIMEOUT)
        LOG.info("Created CronJob %s/%s (%s)", namespace, name, desired["spec"]["schedule"])
        return

    current = api_client.sanitize_for_serialization(job)
    if not any(
        contains_managed_fields(reference, owner)
        for reference in current["metadata"].get("ownerReferences", [])
    ):
        LOG.warning("Conflict: CronJob %s/%s belongs to another resource", namespace, name)
        return
    if current["metadata"].get("deletionTimestamp"):
        return
    if contains_managed_fields(current["spec"], desired["spec"]):
        return

    # The resourceVersion in metadata makes the replacement conditional on our read.
    current["spec"].update(desired["spec"])
    batch.replace_namespaced_cron_job(name, namespace, current, _request_timeout=API_TIMEOUT)
    LOG.info("Updated CronJob %s/%s (%s)", namespace, name, desired["spec"]["schedule"])


def reconcile_name(custom, batch, api_client, query, name, image):
    try:
        backup = custom.get_namespaced_custom_object(
            **query, name=name, _request_timeout=API_TIMEOUT,
        )
        reconcile(batch, api_client, backup, image)
    except ApiException as error:
        if error.status not in {404, 409}:
            LOG.warning("Reconcile failed for %s: HTTP %s %s", name, error.status, error.reason)
    except HTTPError as error:
        LOG.warning("Reconcile transport error for %s: %s", name, type(error).__name__)


def controller_loop(custom, batch, api_client, namespace, image):
    query = {"group": GROUP, "version": VERSION, "namespace": namespace, "plural": PLURAL}
    while True:
        stream = watch.Watch()
        try:
            # The fresh LIST also repairs CronJobs deleted independently of DatabaseBackup.
            snapshot = custom.list_namespaced_custom_object(**query, _request_timeout=API_TIMEOUT)
            version = snapshot["metadata"]["resourceVersion"]
            for backup in snapshot["items"]:
                reconcile_name(custom, batch, api_client, query, backup["metadata"]["name"], image)
            for event in stream.stream(
                custom.list_namespaced_custom_object,
                **query,
                resource_version=version,
                timeout_seconds=WATCH_SECONDS,
                _request_timeout=(5, WATCH_SECONDS + 10),
            ):
                if event["type"] in {"ADDED", "MODIFIED"}:
                    name = event["object"]["metadata"]["name"]
                    reconcile_name(custom, batch, api_client, query, name, image)
        except ApiException as error:
            if error.status == 410:
                LOG.info("Watch resourceVersion expired. Relisting DatabaseBackup resources.")
                continue
            LOG.warning("LIST/WATCH failed: HTTP %s %s", error.status, error.reason)
            time.sleep(3)
        except HTTPError as error:
            LOG.warning("LIST/WATCH transport error: %s", type(error).__name__)
            time.sleep(3)
        finally:
            stream.stop()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.load_incluster_config()
    with client.ApiClient() as api_client:
        controller_loop(
            client.CustomObjectsApi(api_client),
            client.BatchV1Api(api_client),
            api_client,
            os.environ["WATCH_NAMESPACE"],
            os.getenv("POSTGRES_CLIENT_IMAGE", "postgres:16-alpine"),
        )


if __name__ == "__main__":
    main()
