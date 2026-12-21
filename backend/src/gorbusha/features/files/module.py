"""The files slice as composition sees it (files plan §3.1), step by step:

- 1: the contract, the events and the domain;
- 2: the tables, the shareable `file` resource and the account data handler;
- 3: uploads straight to the bucket, their claim by other slices and the sweep;
- 4: the File Manager, downloads through the edge, support's hidden files and the purge;
- 5: the quota's 90 days, its reminders and the inv-11 reconciliation;
- 6a and 6b: Leo's use within the knowledge limit, reindex, and FL-D10's 90 days;
- 7: identity's deletion window and support's audited file actions;
- 8a: the transfer to a workspace and workspaces' events;
- 8c: objects other slices hold (`HeldObjects`) and their previews;
- 9: the `FileReader` port and Leo's `files` toolset.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.files.application.account_data import ACCOUNT_DATA, FilesAccountData
from gorbusha.features.files.application.downloads import Downloads
from gorbusha.features.files.application.file_content import FileContent
from gorbusha.features.files.application.file_edits import FileEdits
from gorbusha.features.files.application.file_manager import FileManager
from gorbusha.features.files.application.file_reader import FilesReader
from gorbusha.features.files.application.file_transfer import FileTransfers
from gorbusha.features.files.application.folders import Folders
from gorbusha.features.files.application.held_objects import HeldObjectsService
from gorbusha.features.files.application.hidden_files import HiddenFiles
from gorbusha.features.files.application.leo_sweep import LeoSweep
from gorbusha.features.files.application.leo_use import LeoUse
from gorbusha.features.files.application.leo_watch import LeoWatch
from gorbusha.features.files.application.previews import Previews
from gorbusha.features.files.application.quota_reconciliation import QuotaReconciliation
from gorbusha.features.files.application.quota_sweep import QuotaSweep
from gorbusha.features.files.application.quota_watch import QuotaWatch
from gorbusha.features.files.application.shares import Shares
from gorbusha.features.files.application.support_files import SupportFiles
from gorbusha.features.files.application.upload_claims import UploadClaims
from gorbusha.features.files.application.upload_links import FileStorage
from gorbusha.features.files.application.upload_sweep import UploadSweep
from gorbusha.features.files.application.uploads import UploadService
from gorbusha.features.files.application.written_files import WrittenFilesService
from gorbusha.features.files.channels.agent_tool_content import FileContentWrites
from gorbusha.features.files.channels.agent_tool_reads import FileReads
from gorbusha.features.files.channels.agent_tool_writes import FileWrites
from gorbusha.features.files.channels.agent_tools import FILES_TOOLS
from gorbusha.features.files.channels.http.admin_files import build_admin_files_router
from gorbusha.features.files.channels.http.files import build_files_router, build_folders_router
from gorbusha.features.files.channels.http.shares import build_shares_router
from gorbusha.features.files.channels.http.storage import build_storage_router
from gorbusha.features.files.channels.http.uploads import build_uploads_router
from gorbusha.features.files.channels.subscriptions import subscriptions
from gorbusha.features.files.channels.tasks import PERIODIC_JOBS, FilesJobs, task_handlers
from gorbusha.features.files.contracts import FILE_READER, UPLOADS
from gorbusha.features.files.contracts.events import (
    FileDeleted,
    FileRestored,
    FileUploaded,
    LeoReindexRequested,
    LeoUseChanged,
)
from gorbusha.features.files.contracts.held_objects import HELD_OBJECTS
from gorbusha.features.files.contracts.written_files import WRITTEN_FILES
from gorbusha.features.files.emails.leo_over_limit import LEO_OVER_LIMIT
from gorbusha.features.files.emails.storage_over_limit import STORAGE_OVER_LIMIT
from gorbusha.features.files.infrastructure.file_records import (
    FILE_RESOURCE,
    FileFolderRecord,
    StorageFileRecord,
)
from gorbusha.features.files.infrastructure.held_records import HeldObjectRecord
from gorbusha.features.files.infrastructure.object_deleter import ObjectDeleter
from gorbusha.features.files.infrastructure.quota_metrics import QuotaMetrics
from gorbusha.features.files.infrastructure.share_records import FileShareRecord
from gorbusha.features.files.infrastructure.short_links import ClckShortener
from gorbusha.features.files.infrastructure.upload_records import (
    ObjectDeletionRecord,
    StorageUsageRecord,
    UploadRecord,
)
from gorbusha.features.files.objectives import FILES_MONITORS
from gorbusha.features.files.settings import FilesSettings, downloads_through_edge


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Uploads, the File Manager with Leo's use, downloads, hidden files, the quota and the
    account data."""
    transactions, ports = services.transactions, services.ports
    files_settings = services.settings.features.get(FilesSettings)
    base = files_settings.files_download_base_url
    upload_base = _upload_base(files_settings)
    share_base = str(services.settings.email.public_base_url).rstrip("/")
    deleter = ObjectDeleter(transactions, services.objects)
    storage = FileStorage(services.objects, services.uploads)
    claims = UploadClaims()
    metrics = QuotaMetrics(services.registry)
    watch = QuotaWatch(transactions, (ports, services.outbox, services.email, metrics))
    leo = LeoUse(ports, services.outbox)
    leo_watch = LeoWatch(transactions, (ports, leo, services.email, metrics))
    hidden = HiddenFiles(transactions, deleter)
    support = SupportFiles(transactions, (ports, services.outbox, watch, leo, leo_watch))
    edge = None if base is None else str(base)
    previews = Previews(transactions, (services.objects, deleter), services.tasks)
    written = WrittenFilesService(transactions, ports, services.outbox)
    held = HeldObjectsService(
        transactions, ports, (services.objects, deleter, edge), (services.tasks, claims)
    )
    jobs = FilesJobs(
        uploads=UploadSweep(transactions, (services.uploads, deleter)),
        previews=previews,
        hidden=hidden,
        quota=QuotaSweep(transactions, watch),
        leo=LeoSweep(transactions, leo_watch),
        reconciliation=QuotaReconciliation(transactions, (services.objects, metrics)),
    )
    handler = FilesAccountData(transactions, (services.objects, services.uploads))
    edits = FileEdits(ports, services.outbox, leo)
    manager = FileManager(transactions, (ports, services.outbox, claims, leo, edits))
    folders = Folders(transactions, (ports, leo))
    reader = FilesReader(transactions, (ports, services.objects))
    downloads = Downloads(transactions, (services.objects, ports), edge)
    shares = Shares(transactions, (services.objects, edge), share_base, ClckShortener())
    items = ActionItems(services.effects, services.outbox)
    content = FileContent(ports, services.objects, (services.outbox, edits))
    tools = (
        *FileReads(transactions, (ports, reader, DocumentReader())).bound(),
        *FileWrites(transactions, (edits, folders, leo, items)).bound(),
        *FileContentWrites(transactions, (content, items)).bound(),
    )
    yield FeatureParts(
        http_routers=(
            build_shares_router(shares, ports, services.rate_limiter),
            build_uploads_router(
                UploadService(transactions, storage, (ports, deleter), upload_base=upload_base),
                ports,
            ),
            build_files_router(
                (manager, downloads, FileTransfers(transactions, (ports, leo))), ports
            ),
            build_folders_router(folders, ports),
            build_storage_router((watch, leo_watch), ports),
            build_admin_files_router(support, ports),
        ),
        task_handlers=task_handlers(jobs),
        periodic_jobs=PERIODIC_JOBS,
        subscriptions=subscriptions((watch, leo_watch), services.outbox),
        email_templates=(STORAGE_OVER_LIMIT, LEO_OVER_LIMIT),
        agent_tools=tools,
        provides=(
            WRITTEN_FILES.bind(written),
            ACCOUNT_DATA_HANDLERS.bind(handler),
            UPLOADS.bind(claims),
            FILE_READER.bind(reader),
            HELD_OBJECTS.bind(held),
        ),
    )


def _upload_base(settings: FilesSettings) -> str | None:
    """The edge address for upload parts; an old download base at /dl implies /ul."""
    if settings.files_upload_base_url is not None:
        return str(settings.files_upload_base_url).rstrip("/")
    if settings.files_download_base_url is not None:
        download = str(settings.files_download_base_url).rstrip("/")
        if download.endswith("/dl"):
            return download[:-3] + "/ul"
    return None


FILES = FeatureModule(
    name="files",
    build=build,
    settings=(FilesSettings,),
    production_checks=(downloads_through_edge,),
    account_data=(ACCOUNT_DATA,),
    monitors=FILES_MONITORS,
    shareable=(FILE_RESOURCE,),
    agent_tools=FILES_TOOLS,
    models=(
        FileFolderRecord,
        StorageFileRecord,
        UploadRecord,
        StorageUsageRecord,
        ObjectDeletionRecord,
        HeldObjectRecord,
        FileShareRecord,
    ),
    events=(FileUploaded, FileDeleted, FileRestored, LeoUseChanged, LeoReindexRequested),
)
