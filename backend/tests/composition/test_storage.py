"""Files go to the one bucket; a bucket out of reach is down without stopping the database."""

from gorbusha.core.health.probes import probe_dependencies
from tests.composition.platform_bench import platform_over_slot
from tests.core.kv.outages import closed_port
from tests.harness.run_slot import RunSlot
from tests.harness.settings import HarnessSettings
from tests.harness.shared_services import SlotBucket


async def keys_in(bucket: SlotBucket) -> list[str]:
    """The keys under the run's prefix of the bucket."""
    page = await bucket.client.list_objects_v2(Bucket=bucket.bucket, Prefix=bucket.root)
    return [item["Key"] for item in page.get("Contents", [])]


async def test_the_platform_writes_to_the_bucket(
    run_slot: RunSlot, harness_settings: HarnessSettings, bucket: SlotBucket
) -> None:
    root = bucket.root
    async with platform_over_slot(run_slot, harness_settings, ()) as bench:
        objects = bench.platform.services.objects
        await objects.put(f"{root}u-1/file.txt", b"x", content_type="text/plain")
        found = await objects.head(f"{root}u-1/file.txt")

    assert await keys_in(bucket) == [f"{root}u-1/file.txt"]
    assert found is not None


async def test_a_bucket_out_of_reach_is_down_and_the_database_is_not(
    run_slot: RunSlot, harness_settings: HarnessSettings
) -> None:
    unreachable = {"S3_ENDPOINT_URL": f"http://127.0.0.1:{closed_port()}"}
    async with platform_over_slot(run_slot, harness_settings, (), overrides=unreachable) as bench:
        statuses = await probe_dependencies(bench.platform.probes)

    assert statuses["storage"] == "down"
    assert statuses["database"] == "ok"
