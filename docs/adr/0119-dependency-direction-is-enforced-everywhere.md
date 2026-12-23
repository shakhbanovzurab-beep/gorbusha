# ADR 0119 — Dependency direction is enforced everywhere, without exceptions or a debt register

- **Status:** accepted on 2026-12-23 within the owner's order to bring the architecture to its target.
- **Supersedes:** [ADR 0087](0087-file-length-baseline.md) (the file-length baseline).
- **Amends:** §5 and §14 of the [target architecture](../design/ARCHITECTURE.md).
- **Followed by:** [ADR 0123](0123-stores-pay-in-cash-and-access-follows-the-account.md): the owner had the code
  no process runs deleted, except the invitations by email.

## Context

The rules were written down, but the checks saw only part of the code. Measured on commit `18445961`:

- import-linter reported 9 contracts kept, yet 80 backend modules in 8 directories had no `__init__.py`, so
  no contract ever read them.
- No check looked at the layers inside a slice or at import cycles. Packages of the core, of single
  slices and `identity` with `workspaces` imported one another in circles.
- 47 files stood in the length baseline. It kept new debt out, but nothing brought the old debt down.
- Suppressed rules (`noqa`, `type: ignore`, `nosec`, `react-doctor-disable`, `biome-ignore`) mostly gave
  no reason, so nobody could tell a false positive from a silenced finding.
- About 2 400 backend lines are reached by no process, and about 2 100 frontend lines were used by nothing.
- §5 of the architecture named 8 slices that do not exist and missed 12 that do.

## Decision

1. **Layers inside a slice.** `module` → wiring → `channels` → `application` → `infrastructure` →
   `contracts` → `domain`, each importing only what stands below it. The import-linter contract
   `slice-layers` is exhaustive: a new package in a slice has to take its place in the list.
2. **No import cycles** at any level: slices, packages, modules (`acyclic`). A lower layer that needs an
   upper one declares a port (`PortKey[Protocol]`), and the upper one binds it; that is how `identity`
   stopped importing `workspaces`.
3. **Every directory with code is a package.** Ruff's `INP` rule fails a directory without `__init__.py`,
   so no module can drop out of the checks again.
4. **Every module is reached from a process.** A test walks the imports from the entrypoints.
   `RUN_OTHERWISE` lists what another program loads, `UNWIRED` what no process runs, each with a reason.
   Both lists are exact: a module that gains a caller must leave them, and a new one cannot join unseen.
5. **The length limit has no register.** 300 lines in `backend/`, 200 in `frontend/` and `site/`, for
   every hand-written file, tests included.
6. **A suppressed rule states its reason** in the same comment or on the line above. `check_repository.py`
   rejects one that does not.
7. **The cabinet follows the same rules** through its architecture test: no cycles between slices or
   files, one order of the shared folders (`config`, `lib` → `hooks`, `i18n` → `components`), another
   slice's `ui` only from `ui` and its `api` only from `model`, no re-exports in any form, no module that
   is never loaded and no export that nothing uses.
8. **The architecture names the slices that exist.** A test keeps §5 equal to `features/` and requires a
   README in every slice.

## Consequences

- An outbox, a clock or a port is a required argument. Optional ones had hidden a defect: the open API
  changed prices and stock without publishing the events other slices wait for.
- A file near its limit is split by responsibility before a feature is added to it.
- The checks run in the existing gates (`lint-imports`, `pytest`, `npm test`, the repository job); none of
  them needs a new dependency.
- `UNWIRED` is visible debt with a name, not an exemption. The owner decides per entry whether the code is
  wired up or deleted. On the day of this decision they had all of it deleted except the four modules of the
  invitations by email, which wait for their own task.

## Alternatives rejected

- **Keep the baseline and lower it over time.** It had not shrunk since it was accepted.
- **A dead-code tool for the cabinet (knip, ts-prune).** The architecture test already reads every file and
  its imports; the check is about forty lines and adds no dependency.
