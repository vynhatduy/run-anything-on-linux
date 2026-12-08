# ADR 0001: Repository Initialization Baseline and Deferred Tech Stack Selection

- **Status**: Accepted
- **Date**: 2026-12-08

## Context

The `run-anything-on-linux` repository initially contained only `LICENSE` (MIT) and an empty `docs/` directory. No concrete product specification (CLI tool, launcher, container runner, or service) or target language/framework has been provided yet.

## Decision

1. Initialize the full engineering governance baseline before writing any application source code:
   - Mandatory bilingual Agent rules in `AGENTS.md`.
   - `README.md` (Vietnamese) and `README.en.md` (English).
   - Synchronized bilingual technical documentation in `docs/vi/` and `docs/en/`.
   - Minimal security-focused `.gitignore` (`.env`, logs, OS artifacts, `worktrees/`).
2. Mandate TDD (Red → Green → Refactor), the no-comment source code rule, and `git worktree` for parallel Agent development.
3. **Defer tech stack selection** (language, framework, build tool, test runner) and avoid generating speculative business code until product requirements are confirmed by the project owner.

## Consequences

- **Positive**: Prevents wasted effort, avoids over-engineering, and prevents introducing mismatched dependencies or structures.
- **Follow-up**: Once the project owner confirms product requirements and target tech stack, create a follow-up ADR, set up the engineering foundation (build, lint, format) and test foundation, and then implement features strictly via TDD.
