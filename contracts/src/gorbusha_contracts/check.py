"""Check of a v2 candidate against the draft baseline: the entry point for slices and the CLI.

The check starts from the baseline: every draft endpoint and frame within the scope
must be found in v2 in a compatible form. New v2 endpoints are not checked:
an addition is compatible by definition (§10: changes are additive only). A scope with
`served_only` holds only the endpoints v2 serves to the contract and lists the others as
not served yet.
"""

from dataclasses import dataclass, field

from gorbusha_contracts.http_check import (
    compare_operation,
    normalize_path,
    operations,
    response_is_untyped,
)
from gorbusha_contracts.inputs import Baseline, BaselineOperation, Candidate, RouteKey, Scope
from gorbusha_contracts.jsonvalue import ContractInputError, JsonObject
from gorbusha_contracts.model import (
    CompatClass,
    Coverage,
    Difference,
    Finding,
    Impact,
    Report,
    locate,
)
from gorbusha_contracts.schema_compare import DocumentPair
from gorbusha_contracts.schema_shape import SchemaDocument
from gorbusha_contracts.ws_catalogue import Endpoint
from gorbusha_contracts.ws_check import (
    compare_connection,
    compare_frame,
    frame_class,
    frame_subject,
)


@dataclass(slots=True)
class _Run:
    """Accumulator of one check run."""

    served_only: bool
    findings: list[Finding] = field(default_factory=list)
    unserved: list[str] = field(default_factory=list)
    operations: int = 0
    routes: int = 0
    endpoints: int = 0
    frames: int = 0
    untyped: int = 0

    def add(
        self,
        differences: list[Difference],
        subject: str,
        compat_class: CompatClass,
        slice_id: str,
    ) -> None:
        self.findings += [locate(item, subject, compat_class, slice_id) for item in differences]

    def is_skipped(self, subject: str, *, served: bool) -> bool:
        """An endpoint v2 does not serve is skipped in served-only mode and listed instead."""
        if served or not self.served_only:
            return False
        self.unserved.append(subject)
        return True


def check(
    baseline: Baseline,
    candidate: Candidate,
    scope: Scope | None = None,
    acceptances: dict[str, str] | None = None,
) -> Report:
    """Compare v2 artifacts with the draft baseline within the given scope."""
    area = scope or Scope()
    run = _Run(served_only=area.served_only)
    in_scope = [
        item
        for item in baseline.operations
        if item.compat_class is not CompatClass.EXCLUDED
        and area.includes(item.slice_id, item.compat_class, item.path)
    ]
    if candidate.openapi is not None:
        _check_operations(baseline, candidate, candidate.openapi, in_scope, run)
    if candidate.routes is not None:
        _check_routes(candidate.routes, candidate.openapi, in_scope, run)
    if candidate.websocket is not None or candidate.routes is not None:
        endpoints = [
            item
            for item in baseline.websocket
            if area.includes(item.slice_id, _endpoint_class(item), item.path)
        ]
        _check_websocket(endpoints, candidate, run)
    return _apply_acceptances(run, acceptances or {})


def _check_operations(
    baseline: Baseline,
    candidate: Candidate,
    candidate_openapi: JsonObject,
    in_scope: list[BaselineOperation],
    run: _Run,
) -> None:
    """Operations from the draft OpenAPI against the v2 OpenAPI."""
    documents = DocumentPair(SchemaDocument(baseline.openapi), SchemaDocument(candidate_openapi))
    draft_operations = operations(baseline.openapi)
    candidate_operations = operations(candidate_openapi)
    for item in in_scope:
        if not item.in_openapi:
            continue
        draft = draft_operations.get(item.key)
        if draft is None:
            raise ContractInputError(f"baseline lists {item.subject} as in OpenAPI, but it is not")
        current = candidate_operations.get(item.key)
        routed = candidate.routes is not None and item.key in candidate.routes
        if run.is_skipped(item.subject, served=current is not None or routed):
            continue
        run.operations += 1
        run.untyped += response_is_untyped(documents.draft, draft)
        if current is not None:
            differences = compare_operation(documents, draft, current)
        elif routed:
            differences = [_NOT_IN_OPENAPI]
        else:
            differences = [_MISSING]
        run.add(differences, item.subject, item.compat_class, item.slice_id)


_NOT_IN_OPENAPI = Difference(
    "operation.not_in_openapi",
    Impact.RISKY,
    "",
    "v2 serves this route but leaves it out of OpenAPI, so its shape cannot be verified",
)
_MISSING = Difference("operation.missing", Impact.BREAKING, "", "v2 does not serve this operation")


def _check_routes(
    routes: frozenset[tuple[str, str]],
    candidate_openapi: JsonObject | None,
    in_scope: list[BaselineOperation],
    run: _Run,
) -> None:
    """Routes outside OpenAPI (pages, links, service endpoints), against the v2 route snapshot."""
    documented = set(operations(candidate_openapi)) if candidate_openapi is not None else set()
    for item in in_scope:
        if item.in_openapi:
            continue
        served = item.key in routes or item.key in documented
        if run.is_skipped(item.subject, served=served):
            continue
        run.routes += 1
        if not served:
            run.add(
                [Difference("route.missing", Impact.BREAKING, "", "v2 does not serve this route")],
                item.subject,
                item.compat_class,
                item.slice_id,
            )


def _endpoint_class(endpoint: Endpoint) -> CompatClass:
    return endpoint.compat_class or CompatClass.UNUSED


_WS_MISSING = Difference(
    "ws.endpoint_missing", Impact.BREAKING, "", "v2 does not serve this WebSocket"
)
_WS_NOT_IN_CATALOGUE = Difference(
    "ws.not_in_catalogue",
    Impact.RISKY,
    "",
    "v2 serves this WebSocket but its catalogue does not describe it, so its frames "
    "cannot be verified",
)


def _check_websocket(endpoints: list[Endpoint], candidate: Candidate, run: _Run) -> None:
    """Draft WebSocket endpoints and frames against the v2 catalogue and route snapshot."""
    catalogued = {normalize_path(item.path): item for item in candidate.websocket or ()}
    routes: frozenset[RouteKey] = candidate.routes or frozenset()
    for draft in endpoints:
        endpoint_class = _endpoint_class(draft)
        subject = f"WS {draft.path}"
        current = catalogued.get(normalize_path(draft.path))
        routed = ("WS", normalize_path(draft.path)) in routes
        if run.is_skipped(subject, served=current is not None or routed):
            continue
        run.endpoints += 1
        if current is None:
            missing = _WS_NOT_IN_CATALOGUE if routed else _WS_MISSING
            run.add([missing], subject, endpoint_class, draft.slice_id)
            continue
        run.add(compare_connection(draft, current), subject, endpoint_class, draft.slice_id)
        current_frames = {frame.key: frame for frame in current.frames}
        for frame in draft.frames:
            run.frames += 1
            run.add(
                compare_frame(frame, current_frames.get(frame.key)),
                frame_subject(draft.path, frame),
                frame_class(draft, frame),
                draft.slice_id,
            )


def _apply_acceptances(run: _Run, acceptances: dict[str, str]) -> Report:
    """Accepted deviations stay in the report but stop being errors."""
    used: set[str] = set()
    findings: list[Finding] = []
    for finding in run.findings:
        reason = acceptances.get(finding.finding_id)
        if reason is None:
            findings.append(finding)
        else:
            used.add(finding.finding_id)
            findings.append(finding.accept(reason))
    return Report(
        findings=tuple(findings),
        coverage=Coverage(
            operations=run.operations,
            routes=run.routes,
            websocket_endpoints=run.endpoints,
            websocket_frames=run.frames,
            untyped_responses=run.untyped,
        ),
        unused_acceptances=tuple(sorted(set(acceptances) - used)),
        unserved=tuple(sorted(run.unserved)),
    )
