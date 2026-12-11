import copy
import unittest
from unittest.mock import Mock

from kubernetes.client.exceptions import ApiException

from controller import desired_cronjob, reconcile


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.batch = Mock()
        self.api_client = Mock()
        self.backup = {
            "metadata": {"namespace": "demo", "name": "backup", "uid": "test-owner"},
            "spec": {
                "schedule": "0 2 * * *",
                "connectionSecretName": "postgres",
                "backupPVCName": "archives",
            },
        }
        self.image = "postgres:16-alpine"

    def run_reconcile(self):
        reconcile(self.batch, self.api_client, self.backup, self.image)

    def test_missing_cronjob_is_created_with_owner(self):
        self.batch.read_namespaced_cron_job.side_effect = ApiException(status=404)
        self.run_reconcile()
        namespace, job = self.batch.create_namespaced_cron_job.call_args.args
        self.assertEqual(namespace, "demo")
        self.assertEqual(job["metadata"]["ownerReferences"][0]["uid"], "test-owner")
        self.assertEqual(job["spec"]["timeZone"], "Etc/UTC")
        self.assertEqual(job["spec"]["concurrencyPolicy"], "Forbid")

    def test_repeated_reconcile_ignores_kubernetes_defaults(self):
        current = desired_cronjob(self.backup, self.image)
        current["spec"]["successfulJobsHistoryLimit"] = 3
        current["spec"]["jobTemplate"]["spec"]["template"]["spec"]["dnsPolicy"] = "ClusterFirst"
        self.api_client.sanitize_for_serialization.return_value = current
        self.run_reconcile()
        self.batch.replace_namespaced_cron_job.assert_not_called()

    def test_update_preserves_object_version_and_unmanaged_fields(self):
        current = desired_cronjob(self.backup, self.image)
        current["metadata"]["resourceVersion"] = "42"
        current["spec"]["successfulJobsHistoryLimit"] = 5
        self.api_client.sanitize_for_serialization.return_value = copy.deepcopy(current)
        self.backup["spec"]["schedule"] = "15 3 * * *"
        self.run_reconcile()
        name, namespace, job = self.batch.replace_namespaced_cron_job.call_args.args
        self.assertEqual((name, namespace), ("backup", "demo"))
        self.assertEqual(job["metadata"]["resourceVersion"], "42")
        self.assertEqual(job["spec"]["schedule"], "15 3 * * *")
        self.assertEqual(job["spec"]["successfulJobsHistoryLimit"], 5)

    def test_foreign_cronjob_is_not_overwritten(self):
        current = desired_cronjob(self.backup, self.image)
        current["metadata"]["ownerReferences"][0]["uid"] = "foreign"
        self.api_client.sanitize_for_serialization.return_value = current
        with self.assertLogs("controller", "WARNING"):
            self.run_reconcile()
        self.batch.replace_namespaced_cron_job.assert_not_called()
        self.batch.create_namespaced_cron_job.assert_not_called()


if __name__ == "__main__":
    unittest.main()
