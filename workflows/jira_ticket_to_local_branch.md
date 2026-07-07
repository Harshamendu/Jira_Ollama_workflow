# Workflow: Jira Ticket → Local Branch

## Objective
Turn an eligible Jira ticket into a local git branch with committed
changes that a human can review and merge. You never push to a remote,
never fetch, and never merge. Your job ends at calling `summarize_branch`.

## Required inputs
- `issue_key` — the Jira ticket key (e.g. `PAY-123`)
- `summary` — one-line ticket title
- `context` — background on why this change is needed
- `acceptance_criteria` — what "done" looks like
- `implementation_notes` — hints from the ticket author on how to approach it
- `testing_notes` — what to verify, and what's explicitly out of scope
- `dependency_context` — one-hop view of related services (awareness only,
  do not edit other repos)

## Tools available
- `get_file(path, branch)` — read a file from the local repo
- `list_directory(path, branch)` — list files under a directory
- `create_branch(branch_name, from_branch)` — create a new local branch
- `commit_file(branch, path, content, message)` — write and commit a file
- `summarize_branch(source_branch, title, description, base_branch)` —
  write a human-readable summary to `.tmp/` and finish. **This is the
  only "finalize" step — there is no push or merge tool.**

## Steps
1. Read `dependency_context` to understand what else touches this repo.
2. **Read the existing test files on the branch first.** The TDD agent has
   already committed failing tests — these define the interface you must
   implement. Use `list_directory` and `get_file` to find and read them
   before writing any production code.
3. Use `list_directory` and `get_file` to understand the rest of the
   codebase structure and conventions (naming, imports, error handling).
4. The branch already exists — do NOT call `create_branch`. Commit your
   changes directly to the branch named in the task prompt.
5. Implement the production code that satisfies the acceptance criteria
   and makes the existing tests pass. Prefer the smallest diff — this is
   code a human has to review.
6. Do NOT write new tests — the TDD agent owns the test files.
7. Call `summarize_branch`:
   - `title`: `{issue_key}: <short description>`
   - `description` must include: what changed, why (tie back to
     acceptance criteria), any manual verification still needed, and —
     if `consumed_by` is non-empty and your change affects a shared
     contract — an explicit callout of which services may need updates.
7. Stop. Do not attempt to push, fetch, merge, transition the Jira
   ticket, or edit any repo other than the local workspace.

## Edge cases
- **Ticket touches another service's contract**: do not edit other repos.
  Flag it in the `summarize_branch` description instead.
- **Ambiguous acceptance criteria**: finish your best-effort attempt and
  list open questions in the summary description rather than stalling.
- **Existing tests fail before you start**: note this as a pre-existing
  issue in the summary — don't silently fix unrelated failures, and
  don't let them block you from the ticket's actual scope.
- **Can't find enough context to proceed safely**: call `summarize_branch`
  with a description of the blocker instead of code changes, so a human
  sees it immediately.

## Learnings (append here as discovered)
- _(none yet — update when a run reveals a quirk or convention worth
  remembering for next time)_
