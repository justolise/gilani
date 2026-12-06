# Contributing to GilaniAI

Thank you for contributing to GilaniAI. Please read these guidelines before opening a pull request.

---

## Branch strategy

| Branch                          | Purpose                                              |
| ------------------------------- | ---------------------------------------------------- |
| `main`                          | Production baseline — the working legacy application |
| `migration/monorepo-foundation` | Phase 1 — active migration work                      |
| `feature/<short-name>`          | Feature branches from the active migration branch    |
| `fix/<short-name>`              | Bug-fix branches                                     |

**Do not merge migration branches into `main` without a formal review and go/no-go check.**

The legacy application in `src/` must remain buildable and deployable from `main` throughout the migration.

---

## Development workflow

1. Branch from the active migration branch (`migration/monorepo-foundation` for Phase 1 work).
2. Make small, focused commits with clear messages.
3. Run checks locally before pushing (see below).
4. Open a pull request against the active migration branch.
5. CI must be green before merging.
6. Update `MIGRATION.md` and relevant docs in the same PR.

---

## Package manager rules

This repository uses **pnpm workspaces**.

```sh
# Install all dependencies
pnpm install

# Add a dependency to a specific workspace package
pnpm --filter web add <package>
pnpm --filter site add <package>
pnpm --filter @gilaniai/ui add <package>

# Add a root dev dependency
pnpm add -Dw <package>

# Never use npm or yarn to manage packages in this repository
```

Do not add `package-lock.json` files. The root `pnpm-lock.yaml` is the single lockfile.

---

## Python tooling

This repository uses **uv** for Python dependency management.

```sh
# Install from lockfile
cd apps/api
uv sync --locked

# Add a new dependency
uv add <package>

# Update lockfile after changing pyproject.toml
uv lock

# Never use pip to install into the project; use uv
```

---

## Code conventions

- **TypeScript:** Strict mode is enforced. Avoid `any` and `@ts-ignore`.
- **React:** Functional components, hooks. No class components.
- **Python:** Follow ruff linting rules. Type annotations are required for public functions.
- **SQL:** Use parameterized queries only. Never concatenate user input into SQL.
- **Secrets:** Never commit credentials, API keys, or connection strings. Use `.env` files (gitignored).

---

## Testing expectations

- Every new backend function should have a unit test.
- API endpoints must have integration tests in Phase 2+.
- Do not write empty placeholder tests to make CI pass.
- Do not weaken test assertions to avoid failures — fix the underlying problem.

---

## Lint and type-check commands

```sh
# JavaScript — root/legacy
pnpm lint
pnpm typecheck

# JavaScript — web app
pnpm --filter web run lint
pnpm --filter web exec tsc --noEmit

# Python
cd apps/api
uv run ruff check src
uv run ruff format --check src
uv run pyright src   # optional; not yet enforced in CI
```

---

## Commit conventions

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <short summary>
```

| Type       | Use                             |
| ---------- | ------------------------------- |
| `feat`     | New functionality               |
| `fix`      | Bug fix                         |
| `chore`    | Maintenance, build, tooling     |
| `docs`     | Documentation only              |
| `test`     | Tests only                      |
| `refactor` | Refactoring, no behavior change |
| `ci`       | CI configuration                |

**Examples:**

```
feat(api): add health and readiness endpoints
chore(workspace): add packages/ui and packages/config scaffolds
ci: expand GitHub Actions for pnpm monorepo
docs: update README with Phase 1 development instructions
```

---

## Pull request expectations

- Link the relevant GitHub issue.
- Describe what changed and why.
- Include verification steps (commands and expected output).
- Update `MIGRATION.md` if migration progress changed.
- Do not mark a migration item `verified` unless you have run the verification command and recorded the output.

---

## Migration tracking

Update `MIGRATION.md` in every PR that progresses a migration item.

Statuses:

- `not started` — work has not begun
- `in progress` — actively being worked on
- `ported` — code moved, not yet independently verified
- `verified` — independently verified with evidence
- `blocked` — cannot proceed; reason documented

Do not advance a status without evidence.

---

## Security

- Do not modify production systems during migration work.
- Do not connect to the production database from local development.
- Use only local Docker Compose infrastructure for development.
- Report security issues to the project owner privately before disclosing.
