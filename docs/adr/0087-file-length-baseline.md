# 0087 — File-length debt has a migration baseline

- **Status:** superseded by [ADR 0119](0119-dependency-direction-is-enforced-everywhere.md) on 2026-12-23: every recorded file
  is under its limit and the baseline is gone. Accepted by the owner on 2026-12-05.
- **Context:** the file-length rule (300 lines in `backend/`, 200 in `frontend/` and `site/`)
  is older than many files that crossed it. The repository job failed on every push because
  of that historical debt, so a real new violation was invisible in the noise.

## Decision

1. `scripts/ci/file-length-baseline.txt` records every file that was already over the limit
   when this ADR was accepted, with its current line count.
2. The repository check passes a recorded file while it stays at or below its recorded size.
   A file that grows, and any new file over the limit, fails.
3. Splitting a recorded file is the way to reduce the baseline; the file may be removed from
   the baseline after it is under the limit. The baseline never allows a new file.
4. The baseline is a debt register, not an exemption: new code follows the limit.

## Consequences

- CI is green on the current tree and red on new debt.
- The remaining debt is visible in one file and can be paid down by slice.
