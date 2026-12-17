# ShiftLedger Maintenance Record

## Maintenance categories

| Type | Change | Risk | Verification |
|---|---|---|---|
| Corrective (done) | Reject `nan` and `inf` hourly rates (PR #2) | Stored records with these values are now rejected on load | Parametrized regression test |
| Adaptive (example, not done) | Support a newer Python version | Standard library behavior may change | Run the full test suite on that version |
| Perfective (done) | Add the `delete` command (commit 77ad5d1) | The wrong shift could be removed | CLI tests for existing and missing IDs |
| Preventive (done) | Add a fixture and edge-case tests (PR #3) | Tests may depend on each other | The fixture returns a new list for each test |

## Bug report

**Title:** Non-finite hourly rates are accepted

**Environment:** Windows, Python 3.13.2, commit aa7823f

**Steps to reproduce:** add a shift with `--rate nan`.

**Expected result:** the shift is rejected and not saved.

**Actual result:** the shift is saved and net pay shows 0.00.

**Evidence:** before the fix, 2 tests failed and 8 passed. After the fix, 10 passed.

**Impact:** wrong pay is reported.

## Git notes

Staging (`git add`) selects the changes that will go into the next commit.
Committing (`git commit`) saves those staged changes as a named snapshot in the project history.

Example commits:

- `Reject non-finite hourly rates`: fixes the bug and adds its regression test.
- `Add fixture and parametrized edge-case tests`: covers boundary values.
- `Resolve README title merge conflict`: combines two competing titles.

## Branch diagram

```mermaid
gitGraph
    commit id: "base"
    branch title-attendance
    commit id: "attendance title"
    checkout main
    commit id: "overtime title"
    merge title-attendance id: "conflict resolved"
```

The overtime title reached `main` by a fast-forward from its own branch.
Commands used: `git switch -c`, `git add`, `git commit`, `git merge`.

Testing after a conflict resolution matters because a hand-edited result is new content
that neither branch has tested.

## Test case selection

- Summary counts of 0, 1 and 3 shifts cover an empty list, one item and several.
- Late minutes 15 and 16 sit on both sides of the grace period.
- Shifts of 8, 8.5 and 16 hours check the overtime start and the maximum length.
- Blank names check the validation error.

## Known limitations

- Mixing times with and without a timezone for one employee crashes with `TypeError`.
- `mark-late --minutes 0` changes a completed shift back to scheduled.

## Not yet tested

- The `mark-late`, `cancel` and `list` CLI commands.
- Negative late minutes.
- Mixed timezone and non-timezone input.
