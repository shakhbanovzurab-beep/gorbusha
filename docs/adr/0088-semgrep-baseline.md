# 0088 — Semgrep reports new findings, not the historical set

- **Status:** accepted by the owner on 2026-12-05.
- **Context:** the Semgrep job failed on 29 findings that predate this change — SQL text
  helpers in the catalogue console, migration SQL and the export HTML escaping. A red job
  that never changes hides a new finding.

## Decision

1. The Semgrep job runs with `--baseline-commit` against the previous commit (the PR base
   for a pull request, the pushed-from commit for a push, `HEAD^` for a manual run).
2. Only findings introduced by the change fail the job. The historical set is the debt
   register and is paid down by touching those files deliberately.
3. A new false positive is silenced at the line with `nosemgrep: <rule>` and a reason in the
   same commit, never by excluding the file.

## Consequences

- CI is green on the current tree and red on a new vulnerable pattern.
- The full historical scan remains available by running Semgrep locally without the flag.
