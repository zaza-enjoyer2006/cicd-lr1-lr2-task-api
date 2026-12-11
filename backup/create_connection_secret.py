"""Create the backup connection Secret from the LR4 deployment's password Secret."""

import argparse
import base64
import json
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="tasks-postgres")
    parser.add_argument("--host", default="tasks-postgres.demo.svc.cluster.local")
    parser.add_argument("--port", default="5432")
    parser.add_argument("--database", default="tasks")
    parser.add_argument("--user", default="tasks")
    args = parser.parse_args()
    kubectl = ["kubectl", "-n", "demo"]
    source = json.loads(subprocess.check_output(
        kubectl + ["get", "secret", args.source, "-o", "json"],
    ))
    connection = {
        "PGHOST": args.host,
        "PGPORT": args.port,
        "PGDATABASE": args.database,
        "PGUSER": args.user,
    }
    encoded = {key: base64.b64encode(value.encode()).decode() for key, value in connection.items()}
    encoded["PGPASSWORD"] = source["data"]["password"]
    secret = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": "users-db-connection", "namespace": "demo"},
        "type": "Opaque",
        "data": encoded,
    }
    subprocess.run(
        kubectl + ["apply", "--server-side", "--field-manager=lab-backup-setup", "-f", "-"],
        input=json.dumps(secret), text=True, check=True,
    )


if __name__ == "__main__":
    main()
