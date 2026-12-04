# 15. NEXT PLAN — Database-Backed User & Token Storage

> **Status: NEXT PLAN — explicitly OUT OF SCOPE for migration phases 1-11.**
> The first migration ships with tokens in the signed Flask session (see
> [08-proposed-flask-architecture.md §8.3](08-proposed-flask-architecture.md)). This document
> specifies the follow-up that moves identity and OAuth credentials into the reserved
> `src/main_app/database/` package. Nothing in phases 1-11 depends on it; the swap is isolated
> behind the `services/auth/` seam.

## 15.1 Motivation

- **Answers Open Question Q5 / Risk R2 for good**: long-lived "remember-me" without 2-year
  client-side encrypted cookies (the PHP pattern with findings S4/S9). Persistence lives
  server-side; the client holds only a session reference to `user_id`.
- **Server-side revocation**: logout deletes the token row — instant, auditable kill switch
  (cookies can only be expired client-side).
- **Audit & ops**: `last_used_at` gives visibility into active users; token rotation
  (`rotated_at`) becomes possible; job logs (`jobs/*.json`) could later move to the same store.
- The layout already reserves `database/{models,services,db_builder,exceptions}` — this plan fills it.

## 15.2 Data model (maintainer-proposed, adopted with the review notes below)

```python
class UserRecord(Model):
    """Stable user identity — source of truth for user_id and username."""

    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(255), unique=True)

    created_at: Mapped[datetime] = mapped_column(
        server_default=func.current_timestamp(),
        default=func.current_timestamp(),
    )

    # One-to-One relationship with UserTokenRecord (SQLAlchemy 2.0 style)
    token: Mapped["UserTokenRecord | None"] = relationship(back_populates="user", uselist=False)


class UserTokenRecord(TimestampMixin, Model):
    """OAuth credentials — child of users table."""

    __tablename__ = "user_tokens"

    # Consolidated PK + FK syntax
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    )

    # LargeBinary maps strictly to Python bytes — store *encrypted* bytes (see review note 1)
    access_token: Mapped[bytes] = mapped_column(LargeBinary(1024))
    access_secret: Mapped[bytes] = mapped_column(LargeBinary(1024))

    last_used_at: Mapped[datetime | None] = mapped_column(nullable=True)
    rotated_at: Mapped[datetime | None] = mapped_column(nullable=True)

    user: Mapped["UserRecord"] = relationship(back_populates="token")
```

The identity/credential split (1:1, `CASCADE` delete, consolidated PK+FK) is sound and adopted
as-is. Review notes **[R]** — small corrections to fold in during implementation:

1. **Encrypt tokens at rest.** `LargeBinary` alone stores plaintext secrets; anyone with ToolsDB
   credentials or a dump would hold usable Commons tokens. Wrap with Fernet
   (`core/crypto.py`, key from INI/env — the same key material planned for `SECRET_KEY`
   rotation) via a `TypeDecorator` (e.g. `EncryptedBytes`) so `crud_service` works with `str`
   and the column holds ciphertext bytes. This preserves the Defuse "encrypted token" spirit
   while moving it server-side.
2. **`last_used_at`: drop `server_default=func.current_timestamp()`** (as drafted). Semantics
   should be *NULL until first authenticated API call*; a server default would make every fresh
   row look "used". Update it in `crud_service.touch()` on each token use (throttled, e.g. at
   most once per minute, to avoid a write per request).
3. **`onupdate="CASCADE"` on the FK is redundant** — `user_id` is the PK of the child and is
   never updated; harmless, but removing it keeps DDL simpler on MariaDB.
4. **Request tokens stay out of the DB.** The pre-authorization request token (initiate →
   callback, lifetime of minutes) remains in the Flask session; only *access* tokens persist.
5. **Numeric MediaWiki user id is not available from the OAuth1 `identify` JWT** (payload
   carries `sub` = username, editcount, groups — no id). `username` unique is therefore the
   natural key; if a canonical MW id is ever needed, fetch it once via
   `action=query&meta=userinfo` (`uiprop=ids`) at callback time and add a nullable
   `mw_user_id` column later.
6. **Logout semantics:** hard-delete the `user_tokens` row (CASCADE-safe), clear the session.
   Optionally keep a `revoked_at` soft-delete variant only if audit history of revocations is
   wanted — not required for parity.
7. **`TimestampMixin`** (created_at/updated_at on `user_tokens`) is good; keep `base.py` as the
   single home of `Model` + mixin so Alembic autogenerate works if the schema grows.

## 15.3 Storage backend on Toolforge

| Option | Verdict |
|---|---|
| **ToolsDB (MariaDB)** — `mysql-credentials` tool, `s###.{db,web}.toolsdb.wmflabs.org` | **Recommended.** Managed, backed up, standard for Toolforge tools; SQLAlchemy 2.0 + `PyMySQL` driver; credentials injected like `INIFILE` (env or `~/.my.cnf`) |
| SQLite file in `~/` | Discouraged: NFS home + SQLite locking under uwsgi workers is fragile; acceptable only for local dev (`DevConfig`) |
| Redis / other | Not available on Toolforge k8s as a service |

`db_builder.py`: engine (`pool_pre_ping=True`, `pool_recycle≈300` for ToolsDB idle timeouts),
session factory (`scoped_session`), `create_all()` bootstrap initially; introduce Alembic only
when the schema first changes.

## 15.4 Integration points (why phases 1-11 stay unaffected)

- `services/auth/` seam: `get_current_credentials()` / `store_credentials()` /
  `drop_credentials()` — session-backed implementation now, DB-backed later; routes and
  decorators (`login_required`) do not change.
- Session content shrinks from `{access_key, access_secret, username}` to `{user_id}` on swap;
  a one-release transition can accept both (session tokens take precedence, then migrate on next
  callback).
- `oauth_service.callback` gains one call: `crud_service.upsert_user_with_token(username,
  key, secret)`; `upload` gains `crud_service.touch(user_id)`.

## 15.5 Next-plan execution sketch (post phase 11)

| Step | Content | Complexity |
|---|---|---|
| N1 | Request ToolsDB access; add `SQLAlchemy>=2.0`, `PyMySQL`, `cryptography` to requirements; `db_builder.py` + `base.py` | Low |
| N2 | Models per §15.2 (with review notes applied) + `EncryptedBytes` TypeDecorator in `core/crypto.py` | Medium |
| N3 | `crud_service.py` (upsert user+token, fetch credentials, touch, delete) + unit tests (SQLite in-memory) | Medium |
| N4 | Flip `services/auth/` seam to DB; session holds `user_id` only; dual-read transition release | Medium |
| N5 | Backfill: none possible/needed (old sessions simply re-authenticate on next login); drop `core/cookies/signing.py` fallback if it was ever used | Low |
| N6 | Optional follow-ons: move `joblog_service` to a `jobs` table; admin view of `last_used_at` | Low |

**Acceptance criteria:** login → token row exists (ciphertext in DB, decryptable only with the
app key); logout → row deleted and API calls rejected; ToolsDB outage → app degrades to
"please log in again" (no 500s on read path); all phase 1-11 tests still green unchanged.

## 15.6 Explicit non-goals for the next plan

- No user management UI, no roles/permissions (every Commons right still comes from the user's
  own OAuth grant).
- No Alembic migrations until the first schema change after bootstrap.
- No replacement of the OAuth flow itself (OAuth 2.0 evaluation remains a separate, later item —
  [14 §14.1 item 12](14-recommendations-and-open-questions.md)).
