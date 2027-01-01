"""Integration tests only against an explicitly isolated local CI database."""
import os,unittest,json,hmac,hashlib,time,secrets,concurrent.futures
from urllib.parse import urlparse
from wallet import WalletStore,WalletError
from stripe_checkout import StripeSandbox

URL=os.getenv("TEST_WALLET_DATABASE_URL")
def safe_test_url():
    if not URL:return False
    p=urlparse(URL)
    if p.hostname not in ("localhost","127.0.0.1","postgres") or p.path!="/sad_test":
        raise RuntimeError("Refusing to run integration tests on a non-test database")
    return True

class SessionFactory:
    calls=0
    @classmethod
    def create(cls,params,options=None):
        cls.calls+=1
        assert "payment_method_types" not in params
        assert params["integration_identifier"].startswith("secretsadeux-sandbox-")
        assert options["idempotency_key"]=="sad-sandbox-"+params["client_reference_id"]
        return {"livemode":False,"id":"cs_test_"+params["client_reference_id"],"url":"https://checkout.stripe.com/c/pay/cs_test_"+params["client_reference_id"]}

@unittest.skipUnless(safe_test_url(),"isolated Postgres service required")
class PostgresTests(unittest.TestCase):
    def setUp(self):
        self.store=WalletStore(database_url=URL);self.token,self.owner=self.store.create()
    def tearDown(self):self.store.close()
    def test_balance_recovery_and_multi_connection(self):
        self.store.credit_test(self.owner,"50","postgres-credit-0001",self.token)
        other=WalletStore(database_url=URL)
        try:
            with concurrent.futures.ThreadPoolExecutor(2) as ex:
                jobs=[ex.submit(x.redeem,self.owner,"couple","postgres-redeem-0001",20,self.token) for x in (self.store,other)]
                for job in jobs:self.assertEqual(job.result()["balance"],30)
            key=self.store.issue_recovery(self.owner,self.token)
            token,owner=other.recover(key)
            self.assertIsNone(self.store.authorize(self.token))
            self.assertEqual(self.store.authorize(token),self.owner)
            self.assertEqual(other.status(owner,token)["owned"],["couple"])
        finally:other.close()
    def test_stripe_test_verified_payment_only_and_replay(self):
        import stripe
        from types import SimpleNamespace
        SessionFactory.calls=0
        fake=SimpleNamespace(v1=SimpleNamespace(checkout=SimpleNamespace(sessions=SessionFactory)))
        secret="whsec_local_integration_fixture"
        adapter=StripeSandbox("sk_test_fixture",secret,"https://example.test",client=fake)
        key="checkout-fixture-0001"
        first=adapter.start(self.store,self.owner,"70",key,self.token)
        second=adapter.start(self.store,self.owner,"70",key,self.token)
        self.assertEqual(first,second);self.assertEqual(SessionFactory.calls,1)
        oid=first["checkout_url"].split("cs_test_")[1]
        self.assertEqual(self.store.status(self.owner)["balance"],0)
        session={"object":"checkout.session","id":"cs_test_"+oid,"livemode":False,"mode":"payment","payment_status":"paid",
                 "amount_total":699,"currency":"cad","client_reference_id":oid,"payment_intent":"pi_fixture_"+oid,
                 "metadata":{"sad_order":oid,"environment":"sandbox"}}
        def signed(patch=None,event_live=False):
            body=json.dumps({"id":"evt_"+secrets.token_hex(8),"object":"event","type":"checkout.session.completed","livemode":event_live,
                "data":{"object":{**session,**(patch or {})}}},separators=(",",":")).encode()
            timestamp=int(time.time())
            sig=hmac.new(secret.encode(),str(timestamp).encode()+b"."+body,hashlib.sha256).hexdigest()
            return body,f"t={timestamp},v1={sig}"
        body,sig=signed()
        with self.assertRaisesRegex(WalletError,"invalid_signature"):adapter.webhook(self.store,body,"t=0,v1=wrong")
        body,sig=signed({"amount_total":1})
        with self.assertRaisesRegex(WalletError,"payment_amount_mismatch"):adapter.webhook(self.store,body,sig)
        body,sig=signed({"payment_status":"unpaid"})
        self.assertTrue(adapter.webhook(self.store,body,sig)["ignored"])
        self.assertEqual(self.store.status(self.owner)["balance"],0)
        body,sig=signed()
        self.assertTrue(adapter.webhook(self.store,body,sig)["credited"])
        self.assertFalse(adapter.webhook(self.store,body,sig)["credited"])
        self.assertEqual(self.store.status(self.owner)["balance"],70)
        self.assertEqual(len(self.store.status(self.owner)["history"]),1)

class StripeGuardTests(unittest.TestCase):
    def test_never_accepts_live_key(self):
        with self.assertRaises(ValueError):StripeSandbox("sk_live_fixture","whsec_fixture","https://example.test")
