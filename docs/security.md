# Security

## Authentication & sessions

- Passwords: **Argon2id** (argon2-cffi defaults, OWASP-aligned), verified with
  the library's constant-time check; `needs_rehash` supports parameter
  upgrades. Plaintext never persists — `RawPassword` redacts its own `repr`.
- Access tokens: HS256 JWT, 15 min TTL, `iss` pinned, `jti` per token.
  **Rotation-ready**: `JWT_SECRET_KEYS` is a list — first key signs, all
  verify; rotate by prepending a new key, drop the old one an access-TTL later.
- Refresh tokens: 384-bit random, stored **only as SHA-256 hashes**, rotated
  on every refresh. Presenting an already-rotated token (theft indicator)
  revokes **all** of the user's sessions. Logout revokes server-side;
  deactivation revokes everything.
- Browser transport: refresh token in an `HttpOnly; Secure; SameSite=Strict`
  cookie scoped to `/graphql`. CSRF surface: mutations require a JSON POST
  (non-simple → CORS preflight) + strict cookie + explicit CORS origin list.
- Login/refresh brute force: sliding-window throttle per client+email
  (in-memory single-replica; Redis implementation slot documented in
  scaling.md) plus Traefik per-IP rate limiting in front.
- Unknown email and wrong password return byte-identical errors — no account
  enumeration oracle (covered by a test).

## GraphQL hardening

Layered demand control — see [graphql/security.md](graphql/security.md) for
limits, cost model and the test matrix. Highlights: trusted-documents-only in
production, cost budget (stricter for anonymous), depth/aliases/tokens/root
caps, 100 KiB body cap (app + Traefik), 10 s operation timeout, batching
rejected, introspection & IDE off in production, unexpected errors masked with
a correlation ID.

## Configuration safety

`Settings` refuses to start production with: debug on, short/example
JWT keys, example DB password, wildcard CORS with credentials, GraphQL IDE
enabled, trusted-documents off (prod), anonymous operations allowed (prod),
insecure refresh cookie. A misconfigured deploy fails its health gate and
auto-rolls back instead of serving traffic insecurely.

## Transport & edge

TLS terminates at Traefik (Let's Encrypt, auto-renew), HTTP→HTTPS redirect,
HSTS + nosniff + frame-deny + referrer-policy headers, per-IP rate limit,
request-body buffering cap. The API container publishes **no** host port;
production PostgreSQL is reached over TLS at its managed provider and Redis
lives on the internal network only; UFW allows 22/80/443.

## Containers & host

Runtime image: slim base, no compilers/uv, non-root UID 1001, `read_only`
root fs (+`tmpfs /tmp`), `cap_drop: ALL`, `no-new-privileges`, healthcheck,
immutable Git-SHA tags. Host: dedicated deploy user, unattended security
updates, key-only SSH (after verification).

## Secrets

Only via environment / GitHub Environment secrets. `.env` is git-ignored and
docker-ignored; `.env.example` contains placeholders only. Logs pass through
a redaction processor (`password`, `token`, `authorization`, `cookie`, …) and
GraphQL logs never include query text or variables. Trivy secret-scanning and
`detect-private-key` pre-commit guard the repo itself.

## Supply chain

Locked installs everywhere (`uv sync --locked`), pip-audit + Trivy in CI,
SBOM + BuildKit provenance published with every image, actions pinned to
commit SHAs, Dependabot on all three ecosystems. No custom cryptography
anywhere — argon2-cffi, PyJWT, `secrets`, `hashlib` only.

## Reporting

Report vulnerabilities privately via GitHub Security Advisories (do not open
public issues).
