import unittest
from unittest.mock import patch, MagicMock
from uuid import uuid4
from psycopg.conninfo import conninfo_to_dict
from portfolio_store import owner_key, PortfolioStore, ConflictError, _safe_dsn

class StoreTest(unittest.TestCase):
    identity={"sub":"opaque-id","iss":"https://accounts.google.com","email":"test@example.com","email_verified":True}
    def test_identity_and_allowlist(self):
        key=owner_key(self.identity,["TEST@example.com"])
        self.assertEqual(len(key),64)
        self.assertNotEqual(key,owner_key({**self.identity,"sub":"other"},["test@example.com"]))
        for bad,allow in [(self.identity,["someone@example.com"]),
                          ({**self.identity,"email_verified":False},["test@example.com"]),
                          ({**self.identity,"iss":"https://evil.example"},["test@example.com"]),
                          ({**self.identity,"sub":""},["test@example.com"])]:
            with self.assertRaises(PermissionError): owner_key(bad,allow)
    def test_tls_required(self):
        d=conninfo_to_dict(_safe_dsn("postgresql://user:pw@localhost/db?sslmode=disable"))
        self.assertEqual(d["sslmode"],"verify-full")
        self.assertEqual(d["sslrootcert"],"system")
    def test_user_scoped_read_and_concurrency(self):
        owner=owner_key(self.identity,["test@example.com"])
        store=PortfolioStore("postgresql://u:p@example.com/db",owner)
        db=MagicMock()
        db.execute.return_value.fetchall.return_value=[]
        with patch.object(store,"_db") as ctx:
            ctx.return_value.__enter__.return_value=db
            self.assertEqual(store.list(),[])
            sql,args=db.execute.call_args.args
            self.assertIn("WHERE owner_id=%s",sql)
            self.assertEqual(args,(owner,))
            p={"id":str(uuid4())}
            db.execute.return_value.fetchone.return_value=None
            with self.assertRaises(ConflictError): store.save(p,5)
            sql,args=db.execute.call_args.args
            self.assertIn("owner_id=%s AND id=%s AND revision=%s",sql)
            self.assertEqual(args[1],owner)
            self.assertEqual(args[-1],5)
            with self.assertRaises(ConflictError): store.delete(p["id"],5)
            self.assertEqual(db.execute.call_args.args[1][0],owner)
            db.execute.return_value.fetchone.return_value={"revision":6}
            self.assertEqual(store.save(p,5),6)

if __name__=="__main__": unittest.main()
