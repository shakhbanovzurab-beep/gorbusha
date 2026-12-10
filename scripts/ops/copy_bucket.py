# ruff: noqa: T201
#!/usr/bin/env python3
"""Copy every object of one S3 bucket into another and verify its content.


The cutover copies `gorbusha-ru` into `gorbusha-eu` (ADR 0090). Object keys stay unchanged;
the target keeps keys it already has. A dry run lists what would be copied. With
`--execute` the script copies each object and compares size and SHA-256 of source and
target before reporting success.

Credentials come from `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` or the local
`LOCAL_S3_ACCESS_KEY_ID`/`LOCAL_S3_SECRET_ACCESS_KEY` pair; they are never printed.

    S3_ENDPOINT_URL=http://127.0.0.1:18333 \
      python scripts/ops/copy_bucket.py --source gorbusha-ru --target gorbusha-eu --execute
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import sys
from dataclasses import dataclass

import aiobotocore.session
from aiobotocore.client import AioBaseClient
from botocore.exceptions import ClientError


@dataclass(frozen=True, slots=True)
class ObjectInfo:
    """One object's key, size and S3 ETag."""

    key: str
    size: int
    etag: str


def _credentials() -> tuple[str, str]:
    access = os.environ.get("AWS_ACCESS_KEY_ID") or os.environ.get("LOCAL_S3_ACCESS_KEY_ID")
    secret = os.environ.get("AWS_SECRET_ACCESS_KEY") or os.environ.get("LOCAL_S3_SECRET_ACCESS_KEY")
    if not access or not secret:
        message = "set AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY or the LOCAL_S3_* pair"
        raise SystemExit(message)
    return access, secret


def _client_kwargs() -> dict[str, str]:
    endpoint = os.environ.get("S3_ENDPOINT_URL") or os.environ.get("HOME_EU_S3_ENDPOINT_URL")
    if not endpoint:
        message = "set S3_ENDPOINT_URL"
        raise SystemExit(message)
    access, secret = _credentials()
    return {
        "endpoint_url": endpoint,
        "aws_access_key_id": access,
        "aws_secret_access_key": secret,
        "region_name": os.environ.get("S3_REGION", "local"),
    }


async def _list(client: AioBaseClient, bucket: str) -> dict[str, ObjectInfo]:
    found: dict[str, ObjectInfo] = {}
    paginator = client.get_paginator("list_objects_v2")
    async for page in paginator.paginate(Bucket=bucket):
        for item in page.get("Contents", []):
            found[item["Key"]] = ObjectInfo(item["Key"], item["Size"], item["ETag"])
    return found


async def _digest(client: AioBaseClient, bucket: str, key: str) -> tuple[int, str]:
    response = await client.get_object(Bucket=bucket, Key=key)
    hasher = hashlib.sha256()
    async with response["Body"] as body:
        async for chunk in body.iter_chunks():
            hasher.update(chunk)
    return response["ContentLength"], hasher.hexdigest()


async def _exists(client: AioBaseClient, bucket: str, key: str) -> ObjectInfo | None:
    try:
        head = await client.head_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise
    return ObjectInfo(key, head["ContentLength"], head["ETag"])


async def _copy(client: AioBaseClient, source: str, target: str, item: ObjectInfo) -> bool:
    current = await _exists(client, target, item.key)
    if current is not None and current.size == item.size and current.etag == item.etag:
        return False
    await client.copy_object(
        Bucket=target,
        Key=item.key,
        CopySource={"Bucket": source, "Key": item.key},
    )
    source_size, source_hash = await _digest(client, source, item.key)
    target_size, target_hash = await _digest(client, target, item.key)
    if (source_size, source_hash) != (target_size, target_hash):
        message = f"content mismatch after copy: {item.key}"
        raise SystemExit(message)
    return True


async def _run(source: str, target: str, *, execute: bool) -> int:
    session = aiobotocore.session.get_session()
    async with session.create_client("s3", **_client_kwargs()) as client:
        objects = await _list(client, source)
        total = sum(item.size for item in objects.values())
        print(f"source {source}: {len(objects)} objects, {total} bytes")
        if not execute:
            print("dry run: pass --execute to copy and verify")
            return 0
        copied = 0
        for item in sorted(objects.values(), key=lambda value: value.key):
            copied += int(await _copy(client, source, target, item))
        print(f"target {target}: {copied} copied, {len(objects) - copied} already identical")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="bucket to read")
    parser.add_argument("--target", required=True, help="bucket to write")
    parser.add_argument(
        "--execute", action="store_true", help="copy and verify; without it only count"
    )
    arguments = parser.parse_args(argv)
    if arguments.source == arguments.target:
        parser.error("source and target are the same bucket")
    return asyncio.run(_run(arguments.source, arguments.target, execute=arguments.execute))


if __name__ == "__main__":
    sys.exit(main())
