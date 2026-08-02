# CI/CD

```mermaid
graph LR
    PR[Pull request] --> CI
    subgraph CI [ci.yml]
        L[lint+mypy] --- G[GraphQL contract] --- T[tests w/ PG17] --- D[docker build check]
    end
    CI -->|merge to main| B[build-image.yml<br/>scan → push :git-sha → provenance+SBOM]
    B --> ST[deploy-staging.yml<br/>auto, if enabled]
    REL[GitHub Release vX.Y.Z] --> PROD[deploy-production.yml<br/>environment approval → SSH deploy → smoke]
    SEC[security.yml<br/>PR + weekly] -.-> PR
```

## Workflows

| File | Trigger | What it does |
|---|---|---|
| `ci.yml` | PR, push to main | `uv lock --check` → `uv sync --locked` → ruff check/format → mypy strict → SDL drift + persisted-manifest validation → **breaking-schema gate** (graphql-inspector diff vs main, PR only) → pytest (unit+integration+API) against a PostgreSQL 17 service container with coverage gate 85% → Docker build (no push) + compose validation. Artifacts (junit/coverage) upload on failure; SDL uploads always. |
| `security.yml` | PR, push, weekly cron | `pip-audit` over the exported lockfile; Trivy filesystem scan (vuln+secret+misconfig) and image scan (HIGH/CRITICAL fail the job); SARIF upload to code scanning; SPDX SBOM artifact. |
| `build-image.yml` | push to main, tags `v*` | buildx with GHA cache → Trivy scan **before** push → push to GHCR tagged `<git-sha>` (+`latest` alias on main, semver on tags) with BuildKit provenance `mode=max` and SBOM. Production deploys only ever reference the SHA tag. |
| `deploy-staging.yml` | successful build on main / manual | Skips unless `vars.STAGING_ENABLED == 'true'`. SSH → `deploy.sh` → smoke test with the **persisted** `CurrentUser` hash + version assertion. Concurrency group prevents overlapping deploys. |
| `deploy-production.yml` | release published / manual dispatch | `production` environment (configure required reviewers for approval), `cancel-in-progress: false`, SSH deploy with automatic rollback inside `deploy.sh`, then external smoke test. |

## Supply-chain hygiene

- Every third-party action is pinned to a **full commit SHA** with the release
  tag in a comment (Dependabot keeps them fresh via the `github-actions`
  ecosystem).
- Workflow `permissions` start from `contents: read`; jobs elevate only what
  they need (`packages: write`, `id-token: write` for provenance,
  `security-events: write` for SARIF).
- No `pull_request_target`, no secrets in PR-triggered jobs, secrets never
  echoed or passed as build args.
- Runtime image contains no Node: the Node-based schema-diff tool runs in CI
  only, pinned (`@graphql-inspector/cli@6.0.8`).
- Dependabot: weekly grouped updates for uv lockfile, GitHub Actions and the
  Dockerfile base image.

## Reproducibility

CI never resolves dependencies freshly: `uv lock --check` proves the lockfile
matches `pyproject.toml`, and every install is `uv sync --locked`. Caching
(uv cache, BuildKit GHA cache) accelerates but cannot change resolution.
