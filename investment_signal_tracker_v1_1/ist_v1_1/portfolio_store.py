"""Server-side per-user PostgreSQL persistence. Never cache portfolio contents."""
from __future__ import annotations
import hashlib
import logging
import certifi
from uuid import UUID
from contextlib import contextmanager
from psycopg import connect
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb
from psycopg.rows import dict_row

TABLE="ist_portfolios_v1"

class ConflictError(RuntimeError):
    pass

def owner_key(identity,allowed_emails):
    """Derive identity exclusively from trusted authenticated OIDC claims."""
    email=str(identity.get("email","")).strip().casefold()
    verified=identity.get("email_verified") in (True,"true","True")
    sub=str(identity.get("sub","")).strip()
    issuer=str(identity.get("iss","")).strip()
    allowed={str(x).strip().casefold() for x in allowed_emails if str(x).strip()}
    if not verified or not email or email not in allowed or not sub or not issuer:
        raise PermissionError("Denne Google-kontoen har ikke tilgang til porteføljeloggen.")
    if issuer not in ("https://accounts.google.com","accounts.google.com"):
        raise PermissionError("Uventet innloggingsleverandør.")
    return hashlib.sha256(("https://accounts.google.com"+"\0"+sub).encode()).hexdigest()

def _safe_dsn(dsn):
    values=conninfo_to_dict(dsn.strip())
    # Use an explicit public CA bundle for bundled libpq on cloud runtimes.
    # Preserve a custom CA path; never relax hostname or certificate verification.
    values["sslmode"]="verify-full"
    if values.get("sslrootcert") in (None,"","system"):
        values["sslrootcert"]=certifi.where()
    values.setdefault("connect_timeout","15")
    return make_conninfo(**values)

def database_error_code(exc):
    """Classify failures without returning exception text, URLs or credentials."""
    msg=str(exc).lower()
    state=getattr(exc,"sqlstate",None)
    if state in ("28P01","28000") or "password authentication failed" in msg or "authentication failed" in msg:
        return "AUTH"
    if state=="3D000" or "database" in msg and "does not exist" in msg:
        return "DATABASE"
    if state=="42501" or "permission denied" in msg:
        return "PERMISSIONS"
    if state in ("42P01","42703"):
        return "SCHEMA"
    if "certificate" in msg or "ssl" in msg or "tls" in msg:
        return "TLS"
    if "channel binding" in msg:
        return "CHANNEL_BINDING"
    if "could not translate host" in msg or "name or service not known" in msg:
        return "HOST"
    if "timeout" in msg or "timed out" in msg or "connection refused" in msg or "network is unreachable" in msg:
        return "NETWORK"
    if "invalid connection" in msg or "invalid uri" in msg or "missing" in msg and "dsn" in msg:
        return "CONFIG"
    return "UNKNOWN"

def log_database_error(exc):
    code=database_error_code(exc)
    logging.getLogger(__name__).warning("IST database check failed: %s",code)
    return code

class PortfolioStore:
    def __init__(self, dsn, owner):
        if not owner or len(owner)!=64:
            raise PermissionError("Ugyldig brukeridentitet")
        self.dsn=_safe_dsn(dsn)
        self.owner=owner

    @contextmanager
    def _db(self):
        # TLS, short-lived connections, individual transaction per mutation.
        with connect(self.dsn,row_factory=dict_row) as conn:
            yield conn

    def check_read(self):
        """Read-only check of the same table and columns used by list(); no rows returned."""
        with self._db() as c:
            c.execute("SELECT id, revision, payload, updated_at FROM public.ist_portfolios_v1 WHERE false").fetchall()

    def initialize(self):
        with self._db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS ist_portfolios_v1 (
                owner_id TEXT NOT NULL, id UUID NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
                payload JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                PRIMARY KEY(owner_id,id))""")

    def list(self):
        with self._db() as c:
            rows=c.execute("""SELECT id, revision, payload, updated_at
                FROM ist_portfolios_v1 WHERE owner_id=%s ORDER BY updated_at DESC""",
                           (self.owner,)).fetchall()
        return [{"id":str(x["id"]),"revision":x["revision"],"portfolio":x["payload"]} for x in rows]

    def create(self,p):
        with self._db() as c:
            c.execute("""INSERT INTO ist_portfolios_v1(owner_id,id,payload)
                VALUES (%s,%s,%s)""",(self.owner,UUID(p["id"]),Jsonb(p)))
        return p["id"]

    def save(self,p,revision):
        # CAS protects concurrent updates on separate devices.
        with self._db() as c:
            row=c.execute("""UPDATE ist_portfolios_v1 SET payload=%s,revision=revision+1,updated_at=now()
                WHERE owner_id=%s AND id=%s AND revision=%s RETURNING revision""",
                          (Jsonb(p),self.owner,UUID(p["id"]),int(revision))).fetchone()
            if row is None:
                raise ConflictError("Porteføljen ble endret på en annen enhet. Last inn på nytt før du prøver igjen.")
        return row["revision"]

    def delete(self,portfolio_id,revision):
        with self._db() as c:
            row=c.execute("""DELETE FROM ist_portfolios_v1 WHERE owner_id=%s AND id=%s AND revision=%s
                RETURNING id""",(self.owner,UUID(portfolio_id),int(revision))).fetchone()
            if row is None:
                raise ConflictError("Porteføljen er endret eller finnes ikke. Last inn på nytt.")
