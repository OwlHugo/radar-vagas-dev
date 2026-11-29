"""Lambda entry point: pull data/ from S3, run the collect, push data/ and site/ back.

Lambda only has /tmp writable, so the project root is rebuilt under /tmp on each run.
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import shutil
from pathlib import Path
from typing import Any

import boto3  # type: ignore[import-not-found]

from radar.collect import collect, format_report
from radar.site import build_site

TASK_ROOT = Path(__file__).parent
WORK = Path("/tmp/radar")


def _download(s3: Any, bucket: str, prefix: str, dest: Path) -> None:
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            target = dest / obj["Key"]
            target.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(bucket, obj["Key"], str(target))


def _upload(s3: Any, bucket: str, src: Path, prefix: str = "") -> None:
    for path in src.rglob("*"):
        if path.is_file():
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            key = prefix + path.relative_to(src).as_posix()
            s3.upload_file(str(path), bucket, key, ExtraArgs={"ContentType": ctype})


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    s3 = boto3.client("s3")
    data_bucket, site_bucket = os.environ["DATA_BUCKET"], os.environ["SITE_BUCKET"]
    secret = os.environ.get("AI_SECRET_ARN")
    if secret:
        value = boto3.client("secretsmanager").get_secret_value(SecretId=secret)
        os.environ["DEEPSEEK_API_KEY"] = value["SecretString"]
    shutil.rmtree(WORK, ignore_errors=True)
    shutil.copytree(TASK_ROOT / "config", WORK / "config")
    os.environ["RADAR_CONFIG_DIR"] = str(WORK / "config")
    _download(s3, data_bucket, "data/", WORK)
    report = asyncio.run(collect(WORK))
    print(format_report(report))
    build_site(WORK)
    _upload(s3, data_bucket, WORK / "data", "data/")
    _upload(s3, site_bucket, WORK / "site")
    return json.loads(report.model_dump_json())
