"""Server-side per-user PostgreSQL persistence. Never cache portfolio contents."""
from __future__ import annotations
import hashlib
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
    values=conninfo_to_dict(dsn)
    # Neon supports TLS. Require verified certificates and encrypted connections.
    # libpq system root store is supported by psycopg's bundled modern libpq.
    if values.get("sslmode") not in ("verify-full",):
        values["sslmode"]="verify-full"
    values.setdefault("sslrootcert","system")
    values.setdefault("connect_timeout","8")
    return make_conninfo(**values)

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
