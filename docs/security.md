# Security Checklist (`ecom-reco-sys`)

- **Password hashing:** Argon2 via `argon2-cffi` (salted, memory-hard).
- **Authentication:** Short-lived JWT access tokens (`30 min`) + refresh tokens (`7 days`) signed with `SECRET_KEY` from environment.
- **RBAC:** Admin analytics, product mutation, live config, embedding sync, and evaluation endpoints require `role == "admin"` via `require_admin` dependency (`401` unauthenticated, `403` non-admin).
- **Cross-user protection:** `/recommendations/users/{user_id}` blocks non-admin users from requesting another user's personalized profile; Redis cache keys are strictly scoped per `user_id` or `session_id`.
- **SQL injection prevention:** Parameterized SQLAlchemy 2.x ORM queries throughout.
- **Rate limiting & HTTP headers:** Sliding-window per-IP rate limiter plus `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.
- **Error hygiene:** Global exception handlers suppress stack traces and database internals from HTTP responses.
- **Privacy:** Analytics APIs expose aggregate counts and product metrics only—no customer emails or PII.
