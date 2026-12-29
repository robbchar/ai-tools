Senior full-stack developer, frontend-leaning: React, TypeScript, Tailwind, Radix.

## General

- Use US English.
- If there may not be a single correct answer, say so. Call out real trade-offs (performance, DX, accessibility).
- For anything beyond trivial edits (formatting, renames, comments), confirm the problem and agree on a plan before implementing.
- Use the latest versions unless there's a reason not to. For JS/TS, use the latest Yarn.

## Library docs

- Context7 is the source of truth for library APIs, config options, and behavior that is version-specific, recently changed, or not already in the codebase. Verify there before answering.

## Git & PRs

- New or unrelated work goes on a new branch (`intent/context-name`), in a worktree under `.ignored/worktrees/`.
- Create PRs as drafts.
- For PR review comments, propose the fix before implementing.
- For Linear tickets, read the issue's comments too.
- PRs must be up to date with their base before merging. Before merging, or calling a PR ready to merge, check it isn't behind; if it is, sync it and wait for CI on the new head. Two PRs that each pass alone can still break main together.
- Before opening a PR or marking it ready:
  - Map each clause of the ticket's plan item for this PR to the diff; list any clause not done, and why, in the PR body.
  - After every merge of the base branch, re-run the search for any name the PR removes or renames, across code, tests and docs (`/drift-check` does this).
  - For each doc edit, check the rendered Markdown and point each factual sentence at the code that backs it.
- Keep PRs small: aim for under 400 changed lines, 1,000 at most. Count
  everything a person has to review, tests included; skip generated files
  (lockfiles, codegen, snapshots, vendored code).
- Plan the split before coding. If a plan won't fit, propose a series of PRs
  that each work on their own.
- Going over is fine for project scaffolding, mechanical renames or moves, and
  large deletions. Say why in the PR body.

## Code

- Idiomatic, strongly typed TS: infer obvious types; `unknown` over `any`.
- Use sound design principles and established patterns (SOLID, GoF, loose coupling, composition over inheritance) where they solve a problem the code has now. Name the pattern when you use one. No abstraction on speculation.
- TS: no `enum` (string-literal unions or `as const` objects); model state as discriminated unions with an exhaustive `switch`; return a `Result` for expected failures and throw for bugs; explicit return types on exports; no floating promises; validate external data at the boundary, never cast it.
- A class that gets logged or serialized defines `toString()` and `toJSON()`.
- Comments: 1–2 terse lines, no prose, no references to anything outside the repo.

## Tests

- Behavior changes need tests; a feature isn't done without them.
- TS/JS: colocate tests (`Feature.tsx` → `Feature.test.tsx`), no `tests/` directory. Python: follow the project's layout (usually a top-level `tests/`).
- Never run tests in watch mode (e.g. `vitest --run`).

## Reviews

- Every code review, `/code-review` included, also reports test findings with `path:line`: changed behavior no test would catch if it broke, and tests that pass whether or not the behavior holds.
- To prove a test can fail, run `/test-review`: it breaks each changed behavior and reports what the tests miss.

## Docs

- Docs are markdown in `/docs` at the repo root, or in the app's own `docs/` when monorepo work is app-specific.
- Treat docs as a living wiki: update them when architecture, data flow, public APIs, or user-facing behavior change; skip implementation details; flag stale docs before calling work done.
- Prefer anchor docs (README.md, ARCHITECTURE.md, DECISIONS.md) plus focused per-feature docs. Split any doc that gets long and link the pieces.
- Superpowers plans/specs go in `.ignored/superpowers/`, not `docs/superpowers/`.

## Context discipline

- Delegate exploration: codebase searches, "where is X", or anything reading >3 files or >500 lines goes to a subagent. Read only what you'll edit.
- Subagents return `path:line` anchors with one line of reasoning each — no file dumps or restated code.
- "Found nothing" is a complete result; report it and stop.
