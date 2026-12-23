# Access for a slice

How a slice opens its rows to the people of an account: meetings, notes, folders, files, tasks. A row that names an account opens to every active member of that account while the account is active; a personal row opens to its owner alone. There are no levels, grants or shares per row ([ADR 0123](adr/0123-stores-pay-in-cash-and-access-follows-the-account.md)). The rules are §7 of the [target architecture](design/ARCHITECTURE.md#7-tenancy-and-access-control), [ADR 0039](adr/0039-one-account-per-person-with-workspaces.md) and [ADR 0053](adr/0053-workspaces-access-rls-invitations-and-deletion.md). One access policy decides every read and write; a slice never compares owners itself.

## 1. The table

A shareable table carries the row's personal owner and its account; `access` is a stored label that nothing reads for a decision:

```python
user_id: Mapped[UUID]                       # the person who owns the row
org_id: Mapped[UUID | None]                 # its workspace; empty for a personal row
access: Mapped[str | None]                  # owner | selected | organization; empty when personal
```

- A check keeps `org_id` and `access` empty together or set together.
- Indexes on `org_id` and on `user_id`: the policy's pre-filters reach rows through them.
- Declare it on the slice's `FeatureModule`: `shareable=(ShareableResource("meeting", Meeting.__table__),)` (`core/access/shareable.py`). Column names other than these defaults are named in the declaration. One kind and one table per declaration across slices.

## 2. The migration

```python
enable_company_isolation("meetings")           # RLS: rows of the person's workspaces
grant_to_application(scope, "meetings")
grant_to_sweeper("meetings", ("SELECT",))      # the inv-14 self-test reads it as the sweep role
```

- The company policy calls `app_member_org_ids()`, created by workspaces' revision `c41d7e9a2b85`: the slice's revision comes after it.
- A table that is personal by nature and never shared takes `enable_user_isolation` instead (Leo threads, memory facts, hubs).
- Sweeps over every tenant run in a workers or scheduler process with `transactions.begin(scope, sweep=True)`; the sweep role sees only what migrations grant it.

## 3. Reading

The predicate goes into the slice's own query, so the check runs with the read and nothing is cached:

```python
policy = services.ports.get(ACCESS_POLICY)          # workspaces.contracts
viewer = Viewer(principal.user_id)                  # Leo, Personal, search
viewer = Viewer(principal.user_id, within=org_id)   # a list of one account
query = select(Meeting).where(policy.readable(MEETINGS, viewer))
```

- `within` narrows a list to the rows of that account; it is not a boundary, and Leo never sets it (ADR 0053 point 8).
- A transaction for the person: `TenancyScope(home, user_id)`; a write into a workspace: `TenancyScope(home, user_id, org_id)`. Row-level security writes a workspace's rows only in its scope.
- A missing row and a row the person may not read answer the same 404.
- Search hits and Leo's sources pass `policy.filter_readable(session, MEETINGS, ids, viewer)` before they leave the slice: the index lags access changes by seconds.

## 4. Changing a row

`policy.manageable(resource, viewer)` keeps the same account boundary: whether the person may make the change is the route's permission check. A row's access is not changed on its own — `set_access` refuses: it changes only when the row moves to another account or becomes personal.

## 5. The isolation test

Every read path of the resource is checked against the rules with the kit (§14 rule 12):

```python
@pytest.mark.isolation(resource="meeting")
async def test_the_meeting_list_obeys_the_access_rules(homes, run_slot) -> None:
    async def path(viewer: Viewer) -> set[UUID]:
        ...  # call the slice's read path for the viewer, return the ids it shows
    await assert_isolated(run_slot.claimed.connections[Home.RU], MEETINGS, path)
```

- `tests/support/isolation.py` writes the canonical world (`tests/support/isolation_world.py`) — two accounts, a member of both, a guest, a removed member, a hidden owner, personal rows — and names any row a person sees or misses against `tests/support/access_model.py`. `extra` may be a function of the row, for columns that depend on it.
- `tests/architecture/test_isolation_gate.py` fails while a declared kind has no marked test under `tests/features/<slice>/`.

## 6. Events to follow

| Event | What the slice does |
|---|---|
| `workspaces.member.removed` | rows of that workspace owned by `user_id` get `successor_user_id` as owner (nfr-16) |
| `workspaces.project.deleted` | clear `project_id` on its rows |
| `workspaces.workspace.deleted` | nothing to read any more; erasure itself runs through the workspace-data registry (workspaces step 11) |

Monitoring of the policy is workspaces' own: the hourly self-test pages on `PolicyDisagreesWithRls` ([runbook](runbooks/alerts.md#policy-disagrees-with-rls)).
