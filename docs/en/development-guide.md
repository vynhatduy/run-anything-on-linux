# Development Guide & Engineering Standards

## 1. Coding Standards

- **No Comments in Code**: Strictly no single-line comments, multi-line comments, JSDoc, XML doc, `TODO`, `FIXME`, or `HACK`. Use meaningful naming, single-responsibility functions/classes, explicit types, and behavior-describing tests instead. The only exception is mandatory license headers or compiler/tooling directives.
- **Simplicity & Clarity**: Avoid magic numbers, magic strings, dead code, unused dependencies, and unnecessary global state.
- **Proper Error Handling**: Never use empty catch blocks; never swallow exceptions; never return fake data to hide real errors.

## 2. Security

- Never hardcode passwords, tokens, API keys, or secrets in source code or config files.
- Validate all inputs at boundaries; guard against command injection and path traversal when interacting with Linux system primitives.
- Never log sensitive information.

## 3. Git & Git Worktree Workflow (Parallel Development)

The repository uses Git `2.43.0` with verified `git worktree` support.

- Do not commit directly to `main` unless explicitly instructed.
- Use scoped branches for each unit of work; after completing a task (once tests, lint, and type checks pass), always commit using standard **Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`).
- When merging into `main` (e.g., `git merge --no-ff`), always include a full **title** and **description**.
- Never run `git push --force`, `git reset --hard`, or `git clean -fd` without explicit permission.
- When multiple sessions or AI Agents work in parallel:
  1. Each Agent must use an isolated `git worktree` and dedicated branch (for example: `git worktree add ../worktrees/feature-x -b feature/x`).
  2. Each Agent has an explicit file ownership scope; never edit another Agent's files or shared contracts without prior agreement.
  3. All tests must pass inside the Agent's own worktree before handoff for diff review and merge.
  4. Remove a worktree only after merging and verifying integration tests on the target branch.

## 4. Bilingual Documentation

All changes to architecture, workflows, APIs, or configuration must update both `docs/vi/` and `docs/en/` synchronously (along with `README.md` / `README.en.md` when usage instructions are affected).
