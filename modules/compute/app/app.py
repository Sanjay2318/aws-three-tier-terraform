"""Three-tier demo app: every page load is recorded in RDS MySQL."""
import json
import os
import time
import urllib.request

from flask import Flask, jsonify, render_template

app = Flask(__name__)

DEMO_MODE = os.environ.get("DEMO_MODE") == "1"
DB_HOST = os.environ.get("DB_HOST", "")
DB_NAME = "appdb"
SECRET_ARN = os.environ.get("DB_SECRET_ARN", "")
REGION = os.environ.get("AWS_REGION", "ap-south-1")

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits (
    id INT AUTO_INCREMENT PRIMARY KEY,
    instance_id VARCHAR(32) NOT NULL,
    az VARCHAR(16) NOT NULL,
    visited_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

_secret_cache = {"value": None, "expires": 0.0}
_identity = {}


def imds(path):
    """Read instance metadata using IMDSv2 (a session token is required)."""
    token_request = urllib.request.Request(
        "http://169.254.169.254/latest/api/token",
        method="PUT",
        headers={"X-aws-ec2-metadata-token-ttl-seconds": "300"},
    )
    token = urllib.request.urlopen(token_request, timeout=2).read().decode()
    request = urllib.request.Request(
        "http://169.254.169.254/latest/meta-data/" + path,
        headers={"X-aws-ec2-metadata-token": token},
    )
    return urllib.request.urlopen(request, timeout=2).read().decode()


def identity():
    """Which server and Availability Zone is handling this request."""
    if not _identity:
        if DEMO_MODE:
            _identity.update(instance_id="i-0demo0000000000", az="ap-south-1a")
        else:
            _identity.update(
                instance_id=imds("instance-id"),
                az=imds("placement/availability-zone"),
            )
    return _identity


def db_credentials():
    """Fetch the DB login from Secrets Manager using the instance's IAM role."""
    import boto3  # imported here so the DEMO_MODE preview needs only Flask

    now = time.time()
    if _secret_cache["value"] is None or now > _secret_cache["expires"]:
        client = boto3.client("secretsmanager", region_name=REGION)
        secret = client.get_secret_value(SecretId=SECRET_ARN)
        _secret_cache["value"] = json.loads(secret["SecretString"])
        _secret_cache["expires"] = now + 300
    return _secret_cache["value"]


def connect():
    import pymysql

    creds = db_credentials()
    try:
        return pymysql.connect(
            host=DB_HOST,
            user=creds["username"],
            password=creds["password"],
            database=DB_NAME,
            connect_timeout=5,
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )
    except pymysql.err.OperationalError:
        _secret_cache["value"] = None  # the password may have rotated: refetch next time
        raise


def read_stats(cur):
    cur.execute("SELECT COUNT(*) AS total, COUNT(DISTINCT instance_id) AS servers FROM visits")
    totals = cur.fetchone()
    cur.execute("SELECT az, COUNT(*) AS hits FROM visits GROUP BY az ORDER BY az")
    by_az = [{"az": r["az"], "hits": r["hits"]} for r in cur.fetchall()]
    cur.execute("SELECT instance_id, az, visited_at FROM visits ORDER BY id DESC LIMIT 8")
    recent = [
        {
            "instance_id": r["instance_id"],
            "az": r["az"],
            "at": r["visited_at"].strftime("%H:%M:%S"),
        }
        for r in cur.fetchall()
    ]
    return {
        "total": totals["total"],
        "servers": totals["servers"],
        "by_az": by_az,
        "recent": recent,
    }


def record_visit_and_read():
    me = identity()
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)
            cur.execute(
                "INSERT INTO visits (instance_id, az) VALUES (%s, %s)",
                (me["instance_id"], me["az"]),
            )
            return read_stats(cur)
    finally:
        conn.close()


def read_only_stats():
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)
            return read_stats(cur)
    finally:
        conn.close()


def demo_stats():
    return {
        "total": 128,
        "servers": 2,
        "by_az": [{"az": "ap-south-1a", "hits": 61}, {"az": "ap-south-1b", "hits": 67}],
        "recent": [
            {"instance_id": "i-04fd0e5c70a237182", "az": "ap-south-1b", "at": "14:02:31"},
            {"instance_id": "i-055212da1f75e2ffa", "az": "ap-south-1a", "at": "14:02:27"},
            {"instance_id": "i-04fd0e5c70a237182", "az": "ap-south-1b", "at": "14:02:22"},
            {"instance_id": "i-055212da1f75e2ffa", "az": "ap-south-1a", "at": "14:02:19"},
            {"instance_id": "i-055212da1f75e2ffa", "az": "ap-south-1a", "at": "14:02:11"},
        ],
    }


@app.route("/")
def index():
    me = identity()
    try:
        stats = demo_stats() if DEMO_MODE else record_visit_and_read()
        error, status = None, 200
    except Exception as exc:
        app.logger.exception("database request failed")
        stats, error, status = None, type(exc).__name__, 503
    return render_template("index.html", me=me, stats=stats, error=error), status


@app.route("/api/stats")
def api_stats():
    try:
        stats = demo_stats() if DEMO_MODE else read_only_stats()
        return jsonify(ok=True, stats=stats)
    except Exception:
        app.logger.exception("stats request failed")
        return jsonify(ok=False), 503


@app.route("/health")
def health():
    # Deliberately does not touch the database: a DB problem must not make the
    # load balancer think the server itself is dead.
    return "ok", 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)