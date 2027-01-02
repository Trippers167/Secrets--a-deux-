"""Production controls: fixtures only, never Stripe or a remote database."""
import concurrent.futures, os, unittest, json, hmac, hashlib, time, uuid
from types import SimpleNamespace
from urllib.parse import urlparse
from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import jwt
from wallet import WalletError
from production_ledger import LiveLedger, TERMS_VERSION
from production_payments import LiveStripe, LiveIdentity, validate_release, validate_staging
from production_api import ProductionGateway

URL=os.getenv("TEST_WALLET_DATABASE_URL")
def safe_ci():
    if not URL:return False
    p=urlparse(URL)
    if p.hostname not in ("localhost","127.0.0.1","postgres") or p.path!="/sad_test":
        raise RuntimeError("Refusing to use a real database")
    return True

class Sessions:
    def __init__(self):self.calls=0
    def create(self,params,options=None):
        self.calls+=1
        oid=params["client_reference_id"]
        assert options["idempotency_key"]=="sad-live-"+oid
        assert "payment_method_types" not in params
        assert params["metadata"]["environment"]=="production"
        return {"id":"cs_live_"+oid.replace("-",""),"url":"https://checkout.stripe.com/c/pay/cs_live_"+oid.replace("-",""),
                "livemode":True,"amount_total":params["line_items"][0]["price_data"]["unit_amount"],"currency":"cad"}

class Fixtures:
    webhook_secret="whsec_ci_only_fixture"
    def fixture(self):
        self.ledger=LiveLedger(URL,local_ci=True)
        self.user=self.ledger.ensure_account(str(uuid.uuid4()))
        self.other=self.ledger.ensure_account(str(uuid.uuid4()))
        self.factory=Sessions()
        fake=SimpleNamespace(v1=SimpleNamespace(checkout=SimpleNamespace(sessions=self.factory)))
        self.stripe=LiveStripe("rk_live_ci_only_fixture",self.webhook_secret,"https://release.example.test",client=fake)
    def consent(self):
        self.ledger.accept_terms(self.user,adult=True,version=TERMS_VERSION)
    def order(self,bundle="50",key="purchase-ci-key-001"):
        self.consent()
        result=self.stripe.start(self.ledger,self.user,bundle,key)
        row=self.ledger.prepare(self.user,bundle,key)
        return str(row["id"]),row["session_id"],result
    def sign(self,obj,kind="checkout.session.completed",event_id=None,live=True):
        event={"id":event_id or "evt_"+uuid.uuid4().hex,"object":"event","type":kind,"livemode":live,"data":{"object":obj}}
        payload=json.dumps(event,separators=(",",":")).encode();ts=int(time.time())
        sig=hmac.new(self.webhook_secret.encode(),str(ts).encode()+b"."+payload,hashlib.sha256).hexdigest()
        return payload,f"t={ts},v1={sig}"
    def event(self,oid,sid,pi,amount=499,**patch):
        return {"object":"checkout.session","id":sid,"livemode":True,"mode":"payment","payment_status":"paid","amount_total":amount,"currency":"cad",
                "client_reference_id":oid,"payment_intent":pi,"metadata":{"sad_order":oid,"environment":"production"},**patch}
    def signed(self,obj,kind="checkout.session.completed",**kwargs):
        return self.stripe.webhook(self.ledger,*self.sign(obj,kind,**kwargs))
    def clean(self):self.ledger.close()

@unittest.skipUnless(safe_ci(),"isolated Postgres CI required")
class LedgerSecurity(Fixtures,unittest.TestCase):
    def setUp(self):self.fixture()
    def tearDown(self):self.clean()

    def test_consent_and_pending_and_prices(self):
        with self.assertRaisesRegex(WalletError,"consent_required"):self.ledger.prepare(self.user,"20","purchase-ci-key-000")
        with self.assertRaisesRegex(WalletError,"consent_required"):self.ledger.accept_terms(self.user,adult=False,version=TERMS_VERSION)
        self.consent()
        with self.assertRaisesRegex(WalletError,"unknown_bundle"):self.ledger.prepare(self.user,"999","purchase-ci-key-000")
        row=self.ledger.prepare(self.user,"20","purchase-ci-key-000")
        self.assertEqual(row["amount_cents"],199)
        self.assertEqual(self.ledger.status(self.user)["balance"],0)
        with self.assertRaisesRegex(WalletError,"payment_pending"):self.ledger.prepare(self.user,"50","purchase-ci-key-002")
        with self.assertRaisesRegex(WalletError,"idempotency_conflict"):self.ledger.prepare(self.user,"50","purchase-ci-key-000")

    def test_credit_only_valid_signed_payment_and_replay(self):
        oid,sid,first=self.order()
        second=self.stripe.start(self.ledger,self.user,"50","purchase-ci-key-001")
        self.assertEqual(first,second);self.assertEqual(self.factory.calls,1)
        pi="pi_"+uuid.uuid4().hex
        e=self.event(oid,sid,pi)
        body,sig=self.sign(e)
        with self.assertRaisesRegex(WalletError,"invalid_signature"):self.stripe.webhook(self.ledger,body,"t=0,v1=bad")
        with self.assertRaisesRegex(WalletError,"incorrect_payment_environment"):self.signed(e,live=False)
        with self.assertRaisesRegex(WalletError,"payment_amount_mismatch"):self.signed({**e,"amount_total":1})
        with self.assertRaisesRegex(WalletError,"payment_amount_mismatch"):self.signed({**e,"currency":"usd"})
        with self.assertRaisesRegex(WalletError,"session_conflict"):self.signed({**e,"id":"cs_live_wrong"})
        self.assertTrue(self.signed({**e,"payment_status":"unpaid"})["ignored"])
        self.assertEqual(self.ledger.status(self.user)["balance"],0)
        with concurrent.futures.ThreadPoolExecutor(2) as x:
            jobs=[x.submit(self.stripe.webhook,self.ledger,body,sig) for _ in range(2)]
            credited=[j.result().get("credited") for j in jobs]
        self.assertEqual(credited.count(True),1)
        self.assertEqual(self.ledger.status(self.user)["balance"],50)
        self.assertEqual(self.ledger.status(self.other)["balance"],0)
        self.assertEqual(len(self.ledger.status(self.user)["history"]),1)
        with self.assertRaisesRegex(WalletError,"price_changed"):self.ledger.redeem(self.user,"mixed","redeem-ci-key-0001",1)
        self.assertEqual(self.ledger.redeem(self.user,"mixed","redeem-ci-key-0001",20)["balance"],30)
        self.assertEqual(self.ledger.redeem(self.user,"mixed","redeem-ci-key-0001",20)["balance"],30)
        self.assertEqual(len(self.ledger.status(self.user)["history"]),2)

    def test_refund_before_and_dispute_after_payment(self):
        oid,sid,_=self.order();pi="pi_"+uuid.uuid4().hex
        self.signed({"object":"charge","livemode":True,"payment_intent":pi},"charge.refunded")
        self.assertTrue(self.signed(self.event(oid,sid,pi))["review"])
        self.assertEqual(self.ledger.status(self.user)["balance"],0)
        self.assertTrue(self.ledger.status(self.user)["frozen"])
        with self.assertRaisesRegex(WalletError,"account_review"):self.ledger.redeem(self.user,"couple","redeem-ci-key-0002",20)
        # A different identity remains isolated.
        self.user=self.other
        oid,sid,_=self.order(); pi="pi_"+uuid.uuid4().hex
        self.assertTrue(self.signed(self.event(oid,sid,pi))["credited"])
        self.signed({"object":"dispute","livemode":True,"payment_intent":pi},"charge.dispute.created")
        self.assertTrue(self.ledger.status(self.user)["frozen"])
        self.assertFalse(self.signed(self.event(oid,sid,pi))["credited"])
        self.assertEqual(self.ledger.status(self.user)["balance"],50)
        with self.assertRaisesRegex(WalletError,"account_review"):self.ledger.prepare(self.user,"20","purchase-ci-key-002")

    def test_daily_spend_cap(self):
        for i in range(3):
            oid,sid,_=self.order("70","purchase-ci-key-"+str(100+i))
            pi="pi_"+uuid.uuid4().hex
            self.assertTrue(self.signed(self.event(oid,sid,pi,amount=699))["credited"])
        self.assertEqual(self.ledger.status(self.user)["balance"],210)
        with self.assertRaisesRegex(WalletError,"daily_limit"):
            self.ledger.prepare(self.user,"70","purchase-ci-key-400")

    def test_signed_payment_recovers_missing_session_and_no_duplicate_credit(self):
        self.consent()
        row=self.ledger.prepare(self.user,"50","purchase-ci-key-lost-001")
        oid=str(row["id"]);sid="cs_live_"+uuid.uuid4().hex;pi="pi_"+uuid.uuid4().hex
        e=self.event(oid,sid,pi)
        with self.assertRaisesRegex(WalletError,"payment_amount_mismatch"):
            self.signed({**e,"amount_total":199})
        self.assertIsNone(self.ledger.prepare(self.user,"50","purchase-ci-key-lost-001")["session_id"])
        self.assertTrue(self.signed(e)["credited"])
        self.assertEqual(self.ledger.status(self.user)["balance"],50)
        self.assertTrue(self.signed(e)["duplicate"])
        self.assertEqual(len(self.ledger.status(self.user)["history"]),1)
        with self.assertRaisesRegex(WalletError,"session_conflict"):
            self.signed({**e,"id":"cs_live_"+uuid.uuid4().hex})
        self.assertEqual(self.ledger.status(self.other)["balance"],0)

    def test_lost_session_expiry_recovers_pending_without_credit(self):
        self.consent()
        row=self.ledger.prepare(self.user,"50","purchase-ci-key-lost-002")
        oid=str(row["id"]);sid="cs_live_"+uuid.uuid4().hex;pi="pi_"+uuid.uuid4().hex
        e=self.event(oid,sid,pi)
        with self.assertRaisesRegex(WalletError,"invalid_terminal_payment_status"):
            self.signed(e,"checkout.session.expired")
        with self.assertRaisesRegex(WalletError,"payment_amount_mismatch"):
            self.signed({**e,"amount_total":199,"payment_status":"unpaid"},"checkout.session.expired")
        self.assertIsNone(self.ledger.status(self.user)["pending_order"]["checkout_url"])
        self.assertTrue(self.signed({**e,"payment_status":"unpaid"},"checkout.session.expired")["closed"])
        self.assertIsNone(self.ledger.status(self.user)["pending_order"])
        self.assertEqual(self.ledger.status(self.user)["balance"],0)
        self.assertNotEqual(str(self.ledger.prepare(self.user,"20","purchase-ci-key-after-expire")["id"]),oid)

    def test_stale_creation_does_not_create_second_checkout(self):
        self.consent()
        row=self.ledger.prepare(self.user,"50","purchase-ci-key-stale-001")
        self.ledger.db.execute("UPDATE live_wallet.orders SET created_at=now()-interval '26 minutes' WHERE id=?",(str(row["id"]),))
        with self.assertRaisesRegex(WalletError,"payment_recovery_required"):
            self.stripe.start(self.ledger,self.user,"50","purchase-ci-key-stale-001")
        self.assertEqual(self.factory.calls,0)
        self.assertTrue(self.ledger.status(self.user)["pending_order"]["recovery_required"])
        with self.assertRaisesRegex(WalletError,"payment_pending"):
            self.ledger.prepare(self.user,"20","purchase-ci-key-stale-002")
        self.assertEqual(self.ledger.status(self.user)["balance"],0)

    def test_expiry_releases_pending_order_but_never_mints(self):
        oid,sid,_=self.order()
        obj=self.event(oid,sid,"pi_"+uuid.uuid4().hex,payment_status="unpaid")
        self.signed(obj,"checkout.session.expired")
        self.assertEqual(self.ledger.status(self.user)["balance"],0)
        other=self.ledger.prepare(self.user,"20","purchase-ci-key-456")
        self.assertNotEqual(str(other["id"]),oid)

class AuthAndRelease(unittest.TestCase):
    def test_release_gate(self):
        with self.assertRaises(ValueError):validate_release({"APP_ENV":"demo"})
        with self.assertRaises(ValueError):validate_release({"APP_ENV":"production","WALLET_DATABASE_URL":"demo"})
        with self.assertRaises(ValueError):LiveStripe("sk_test_bad","whsec_fixture","https://release.example.test")
        with self.assertRaises(ValueError):LiveStripe("rk_live_fixture","whsec_fixture","https://secrets-a-deux-v2-test.onrender.com")

    def test_staging_environment_has_no_live_credentials(self):
        origin="https://sad-staging.example.test"
        auth="https://auth-staging.example.test"
        env={"APP_ENV":"staging","PUBLIC_ORIGIN":origin,"STAGING_DATABASE_URL":"postgresql://stage@example.test/db",
             "STAGING_AUTH_BASE_URL":auth+"/db/auth","STAGING_AUTH_JWKS_URL":auth+"/db/auth/.well-known/jwks.json","STAGING_AUTH_AUDIENCE":auth,
             "STAGING_TERMS_URL":origin+"/stage-terms","STAGING_PRIVACY_URL":origin+"/stage-privacy","STAGING_SUPPORT_EMAIL":"staging@example.test"}
        self.assertFalse(validate_staging(env))
        with self.assertRaises(ValueError):validate_release(env)
        for extra in ({"LIVE_DATABASE_URL":"wrong"},{"STRIPE_LIVE_SECRET_KEY":"wrong"},{"STRIPE_TEST_SECRET_KEY":"wrong"},
                      {"STAGING_NEW_SALES":"1"},{"PUBLIC_ORIGIN":"https://real.example.test"},
                      {"STAGING_AUTH_AUDIENCE":"another"},{"STRIPE_STAGING_SECRET_KEY":"rk_live_fixture","STRIPE_STAGING_WEBHOOK_SECRET":"whsec_fixture"}):
            with self.assertRaises(ValueError):validate_staging({**env,**extra})
        self.assertTrue(validate_staging({**env,"STAGING_NEW_SALES":"1","STRIPE_STAGING_SECRET_KEY":"rk_test_fixture","STRIPE_STAGING_WEBHOOK_SECRET":"whsec_fixture"}))
        with self.assertRaises(ValueError):LiveStripe("rk_live_fixture","whsec_fixture",origin,environment="staging")
        with self.assertRaises(ValueError):LiveStripe("rk_test_fixture","whsec_fixture",origin)

    def test_verified_issuer_signature_expiry(self):
        private=Ed25519PrivateKey.generate()
        public=private.public_key()
        ks=SimpleNamespace(get_signing_key_from_jwt=lambda t:SimpleNamespace(key=public))
        identity=LiveIdentity("https://auth.example.test/db/auth","https://auth.example.test/db/auth/.well-known/jwks.json","sad",key_client=ks)
        user=str(uuid.uuid4());now=int(time.time())
        claims={"iss":"https://auth.example.test","sub":user,"iat":now,"exp":now+900,"aud":"sad"}
        tok=lambda c,key=private:jwt.encode(c,key,algorithm="EdDSA",headers={"kid":"fixture"})
        self.assertEqual(identity.verify(tok(claims)),user)
        for c,k in (({**claims,"iss":"https://other.example.test"},private),({**claims,"aud":"other"},private),
                    ({**claims,"exp":now-60,"iat":now-900},private),(claims,Ed25519PrivateKey.generate())):
            with self.assertRaisesRegex(WalletError,"wallet_unauthorized"):identity.verify(tok(c,k))

    def test_live_mount_rejects_demo_routes(self):
        app=web.Application()
        async def x(req):return web.json_response({})
        app.router.add_get("/api/wallet/status",x)
        gateway=ProductionGateway(None,None,None,"https://release.example.test",False)
        with self.assertRaises(ValueError):gateway.mount(app)

@unittest.skipUnless(safe_ci(),"isolated Postgres CI required")
class LiveAPITest(Fixtures,AioHTTPTestCase):
    async def get_application(self):
        self.fixture()
        # Auth provider validation is tested with signed EdDSA tokens above.
        self.ledger.verified_user=lambda user:user==self.user
        class Identity:
            def verify(inner,token):
                if token=="fixture-session":return self.user
                raise WalletError("wallet_unauthorized",401)
        self.gateway=ProductionGateway(self.ledger,Identity(),self.stripe,"https://release.example.test",False)
        app=web.Application(client_max_size=4096);self.gateway.mount(app)
        return app
    async def asyncTearDown(self):
        try:await super().asyncTearDown()
        finally:self.clean()
    async def test_access_control_and_pause(self):
        r=await self.client.get("/api/live-wallet/status");self.assertEqual(r.status,401)
        auth={"Authorization":"Bearer fixture-session","Origin":"https://release.example.test"}
        r=await self.client.get("/api/live-wallet/status",headers=auth);self.assertEqual(r.status,200)
        self.assertFalse((await r.json())["new_sales"])
        r=await self.client.post("/api/live-wallet/consent",json={"adult_confirmed":True,"terms_version":TERMS_VERSION},headers={**auth,"Origin":"https://evil.example"});self.assertEqual(r.status,403)
        r=await self.client.post("/api/live-wallet/consent",json={"adult_confirmed":True,"terms_version":TERMS_VERSION},headers=auth);self.assertEqual(r.status,200)
        r=await self.client.post("/api/live-wallet/checkout",json={"bundle":"20","request_id":"purchase-ci-key-123"},headers=auth);self.assertEqual(r.status,403)
        r=await self.client.post("/api/live-wallet/test-credit",json={"bundle":"20"},headers=auth);self.assertEqual(r.status,404)
        r=await self.client.post("/api/wallet/test-credit",json={"bundle":"20"},headers=auth);self.assertEqual(r.status,404)
        self.assertEqual(self.factory.calls,0)

class LiveReleaseServerTest(AioHTTPTestCase):
    async def get_application(self):
        from unittest.mock import patch
        import server
        opts={"APP_ENV":"production","PUBLIC_ORIGIN":"https://release.example.test","LIVE_AUTH_BASE_URL":"https://auth.example.test/neondb/auth",
              "LIVE_TERMS_URL":"https://release.example.test/terms","LIVE_PRIVACY_URL":"https://release.example.test/privacy","LIVE_SUPPORT_EMAIL":"support@example.test"}
        self.env=patch.dict(os.environ,opts,clear=False);self.env.start()
        self.gateway=ProductionGateway(SimpleNamespace(close=lambda:None),None,None,opts["PUBLIC_ORIGIN"],False)
        with patch.object(ProductionGateway,"from_environment",return_value=self.gateway):
            return server.make_app(premium_preview=False)
    async def asyncTearDown(self):
        try:await super().asyncTearDown()
        finally:self.env.stop()
    async def test_production_home_and_no_demo_api(self):
        r=await self.client.get("/");self.assertEqual(r.status,200);page=await r.text()
        self.assertIn('data-wallet-mode="production"',page)
        self.assertIn('src="/wallet-live.js"',page)
        self.assertIn('Recevoir un code',page)
        self.assertNotIn('Créer mon portefeuille de test',page)
        self.assertNotIn('src="/wallet.js"',page)
        self.assertIn("https://auth.example.test",r.headers["Content-Security-Policy"])
        r=await self.client.get("/wallet-live.js");self.assertEqual(r.status,200)
        r=await self.client.get("/wallet.js");self.assertEqual(r.status,404)
        r=await self.client.get("/health");data=await r.json();self.assertFalse(data["payments_live"]);self.assertFalse(data["wallet_demo"])
        r=await self.client.get("/api/wallet/status");self.assertEqual(r.status,404)
        r=await self.client.post("/api/stripe/test-webhook",json={});self.assertEqual(r.status,404)


@unittest.skipUnless(safe_ci(),"isolated Postgres CI required")
class StagingSecurity(Fixtures,unittest.TestCase):
    def setUp(self):
        self.ledger=LiveLedger(URL,local_ci=True,environment="staging")
        self.user=self.ledger.ensure_account(str(uuid.uuid4()))
        self.other=self.ledger.ensure_account(str(uuid.uuid4()))
        class StageSessions:
            def create(inner,params,options=None):
                oid=params["client_reference_id"]
                assert options["idempotency_key"]=="sad-stage-"+oid
                assert params["metadata"]["environment"]=="staging"
                return {"id":"cs_test_"+oid.replace("-",""),"url":"https://checkout.stripe.com/c/pay/cs_test_"+oid.replace("-",""),
                        "livemode":False,"amount_total":params["line_items"][0]["price_data"]["unit_amount"],"currency":"cad"}
        fake=SimpleNamespace(v1=SimpleNamespace(checkout=SimpleNamespace(sessions=StageSessions())))
        self.stripe=LiveStripe("rk_test_ci_fixture",self.webhook_secret,"https://sad-staging.example.test",client=fake,environment="staging")
    def tearDown(self):self.clean()
    def test_staging_rejects_live_and_credits_test_only_once(self):
        oid,sid,_=self.order()
        e=self.event(oid,sid,"pi_"+uuid.uuid4().hex,livemode=False,metadata={"sad_order":oid,"environment":"staging"})
        with self.assertRaisesRegex(WalletError,"incorrect_payment_environment"):self.signed(e,live=True)
        with self.assertRaisesRegex(WalletError,"invalid_checkout_order"):self.signed({**e,"metadata":{"sad_order":oid,"environment":"production"}},live=False)
        with self.assertRaisesRegex(WalletError,"invalid_checkout_order"):self.signed({**e,"id":"cs_live_"+uuid.uuid4().hex},live=False)
        self.assertTrue(self.signed(e,live=False)["credited"])
        self.assertTrue(self.signed(e,live=False)["duplicate"])
        self.assertEqual(self.ledger.status(self.user)["balance"],50)
        self.assertEqual(self.ledger.status(self.other)["balance"],0)


class StagingServerTest(AioHTTPTestCase):
    async def get_application(self):
        from unittest.mock import patch
        import server
        origin="https://sad-staging.example.test"
        opts={"APP_ENV":"staging","PUBLIC_ORIGIN":origin,"STAGING_AUTH_BASE_URL":"https://auth-staging.example.test/neondb/auth",
              "STAGING_TERMS_URL":origin+"/stage-terms","STAGING_PRIVACY_URL":origin+"/stage-privacy","STAGING_SUPPORT_EMAIL":"support@example.test"}
        self.env=patch.dict(os.environ,opts,clear=False);self.env.start()
        self.gateway=ProductionGateway(SimpleNamespace(close=lambda:None),None,None,origin,False,mode="staging")
        with patch.object(ProductionGateway,"from_environment",return_value=self.gateway):
            return server.make_app(premium_preview=False)
    async def asyncTearDown(self):
        try:await super().asyncTearDown()
        finally:self.env.stop()
    async def test_staging_labeled_and_no_payment_routes_when_identity_only(self):
        r=await self.client.get("/");self.assertEqual(r.status,200);page=await r.text()
        self.assertIn('data-release-mode="staging"',page);self.assertIn("MODE TEST",page)
        r=await self.client.get("/stage-terms");self.assertEqual(r.status,200)
        r=await self.client.get("/stage-privacy");self.assertEqual(r.status,200)
        r=await self.client.get("/health");j=await r.json();self.assertEqual(j["release_mode"],"staging")
        self.assertFalse(j["payments_live"]);self.assertFalse(j["stripe_test"]);self.assertFalse(j["wallet_demo"])
        for path in ("/api/stripe/live-webhook","/api/stripe/test-webhook","/api/stripe/staging-webhook","/api/wallet/test-credit"):
            r=await self.client.post(path,json={});self.assertEqual(r.status,404)

class OwnerAdminAccess(AioHTTPTestCase):
    async def get_application(self):
        from owner_admin import OwnerAdmin
        self.owner=str(uuid.uuid4());self.player=str(uuid.uuid4());self.revoked=str(uuid.uuid4())
        self.freeze_calls=[];self.overview_calls=[]
        class Identity:
            def verify(inner,token):
                mapping={"owner":self.owner,"player":self.player,"revoked":self.revoked}
                if token not in mapping:raise WalletError("wallet_unauthorized",401)
                return mapping[token]
        ledger=SimpleNamespace(db=None,verified_user=lambda x:x!=self.revoked)
        gateway=ProductionGateway(ledger,Identity(),None,"https://sad-staging.example.test",False,mode="staging")
        self.admin=OwnerAdmin(gateway,self.owner,"https://auth.example.test/neondb/auth")
        self.admin.mfa=SimpleNamespace(
            status=lambda:{"enrolled":True},
            permits=lambda token,proof:token=="owner" and proof=="fixture-proof",
            enroll_secret=lambda code:{"secret":"fixture-only"},
            verify=lambda token,code,bootstrap:{"proof":"fixture-proof","expires_in":600})
        self.admin.overview=lambda page:(self.overview_calls.append(page) or {"mode":"staging","page":page})
        self.admin.freeze=lambda target,reason:(self.freeze_calls.append((target,reason)) or {"frozen":True})
        app=web.Application(client_max_size=4096);self.admin.mount(app);return app
    async def test_owner_only_and_no_data_in_shell(self):
        r=await self.client.get("/admin");self.assertEqual(r.status,200)
        page=await r.text();self.assertNotIn(self.owner,page);self.assertIn("Connexion propriétaire",page)
        for token in ("", "invalid","player","revoked"):
            r=await self.client.get("/api/admin/overview",headers={"Authorization":"Bearer "+token})
            self.assertEqual(r.status,403)
            self.assertEqual((await r.json())["error"],"admin_denied")
        self.assertEqual(self.overview_calls,[])
        r=await self.client.get("/api/admin/overview",headers={"Authorization":"Bearer owner"})
        self.assertEqual(r.status,403);self.assertEqual((await r.json())["error"],"mfa_required")
        self.assertEqual(self.overview_calls,[])
        r=await self.client.get("/api/admin/overview?page=2",headers={"Authorization":"Bearer owner","X-Admin-MFA":"fixture-proof"})
        self.assertEqual(r.status,200);self.assertEqual(self.overview_calls,[2])
        self.assertEqual(r.headers["Cache-Control"],"no-store")
        for q in ("-1","1001","abc","9%20OR%201"):
            r=await self.client.get("/api/admin/overview?page="+q,headers={"Authorization":"Bearer owner","X-Admin-MFA":"fixture-proof"})
            self.assertEqual(r.status,400)
    async def test_freeze_protected_by_owner_origin_and_confirmation(self):
        body={"target":self.player,"reason":"security_review","confirm":True}
        origin="https://sad-staging.example.test"
        for token in ("invalid","player"):
            r=await self.client.post("/api/admin/freeze",json=body,headers={"Authorization":"Bearer "+token,"Origin":origin})
            self.assertEqual(r.status,403)
        h={"Authorization":"Bearer owner","Origin":origin,"X-Admin-MFA":"fixture-proof"}
        r=await self.client.post("/api/admin/freeze",json=body,headers={**h,"Origin":"https://evil.example"});self.assertEqual(r.status,403)
        r=await self.client.post("/api/admin/freeze",json={**body,"confirm":False},headers=h);self.assertEqual(r.status,400)
        self.assertEqual(self.freeze_calls,[])
        r=await self.client.post("/api/admin/freeze",json=body,headers=h);self.assertEqual(r.status,200)
        self.assertEqual(self.freeze_calls,[(self.player,"security_review")])
        for path in ("/api/admin/unfreeze","/api/admin/credit","/api/admin/refund"):
            r=await self.client.post(path,json=body,headers=h);self.assertEqual(r.status,404)

@unittest.skipUnless(safe_ci(),"isolated Postgres CI required")
class OwnerAdminDatabase(Fixtures,unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from owner_admin import OwnerAdmin
        self.fixture()
        self.ledger.db.executescript((Path(__file__).parent/"owner_admin_schema.sql").read_text())
        gateway=ProductionGateway(self.ledger,None,self.stripe,"https://release.example.test",False)
        self.admin=OwnerAdmin(gateway,self.user,"https://auth.example.test/neondb/auth")
    def tearDown(self):self.clean()
    def test_freeze_atomic_idempotent_and_audited(self):
        with self.assertRaisesRegex(WalletError,"cannot_freeze_owner"):
            self.admin.freeze(self.user,"security_review")
        with self.assertRaisesRegex(WalletError,"invalid_reason"):
            self.admin.freeze(self.other,"invalid")
        self.assertTrue(self.admin.freeze(self.other,"security_review")["changed"])
        self.assertFalse(self.admin.freeze(self.other,"security_review")["changed"])
        audit=self.ledger.db.execute("SELECT count(*) AS n FROM live_wallet.admin_audit WHERE target_user_id=?",(self.other,)).fetchone()
        self.assertEqual(audit["n"],1)
        self.assertTrue(self.ledger.status(self.other)["frozen"])
        self.assertEqual(self.ledger.status(self.other)["balance"],0)
        self.assertFalse(self.ledger.status(self.user)["frozen"])
        overview=self.admin.overview(0)
        self.assertGreaterEqual(overview["counts"]["frozen"],1)
        self.assertIn("audits",overview)
        self.assertNotIn("email",str(overview))

class AdminMFAPrimitive(unittest.TestCase):
    def test_rfc_hotp_vector_and_counter(self):
        from admin_mfa import hotp,match_counter
        seed=b"12345678901234567890"
        self.assertEqual(hotp(seed,0),"755224")
        self.assertEqual(hotp(seed,1),"287082")
        self.assertEqual(hotp(seed,2),"359152")
        self.assertEqual(match_counter(seed,"287082",30,-1),1)
        self.assertIsNone(match_counter(seed,"287082",30,1))
        self.assertIsNone(match_counter(seed,"359152",0,-1))
        self.assertIsNone(match_counter(seed," 287082",30,-1))

@unittest.skipUnless(safe_ci(),"isolated Postgres CI required")
class AdminMFADatabase(Fixtures,unittest.TestCase):
    def setUp(self):
        from admin_mfa import AdminMFA
        from pathlib import Path
        self.fixture()
        self.ledger.db.executescript((Path(__file__).parent/"admin_mfa_schema.sql").read_text())
        self.now=1800000000
        self.root="fixture-root-only-for-automated-testing"
        self.bootstrap="fixture-bootstrap-only"
        self.make=lambda:AdminMFA(self.ledger.db,self.user,"staging",self.root,self.bootstrap,clock=lambda:self.now)
        self.mfa=self.make()
    def tearDown(self):self.clean()
    def test_setup_replay_proof_expiry_and_restart(self):
        from admin_mfa import hotp
        self.assertFalse(self.mfa.status()["enrolled"])
        with self.assertRaisesRegex(WalletError,"mfa_setup_denied"):self.mfa.enroll_secret("invalid")
        secret=self.mfa.enroll_secret(self.bootstrap)
        self.assertEqual(len(secret["secret"]),32)
        counter=self.now//30
        code=hotp(self.mfa.seed,counter)
        with self.assertRaisesRegex(WalletError,"mfa_code_invalid"):self.mfa.verify("jwt-one",code)
        reply=self.mfa.verify("jwt-one",code,self.bootstrap)
        proof=reply["proof"]
        self.assertTrue(self.mfa.status()["enrolled"])
        self.assertFalse(self.mfa.status()["setup_available"])
        self.assertTrue(self.make().permits("jwt-one",proof)) # durability
        self.assertFalse(self.mfa.permits("jwt-other",proof))
        self.assertFalse(self.mfa.permits("jwt-one",proof+"x"))
        with self.assertRaisesRegex(WalletError,"mfa_already_enrolled"):self.make().enroll_secret(self.bootstrap)
        with self.assertRaisesRegex(WalletError,"mfa_code_invalid"):self.make().verify("jwt-one",code)
        self.now+=300
        fresh=self.make().verify("jwt-one",hotp(self.mfa.seed,self.now//30))["proof"]
        self.assertFalse(self.mfa.permits("jwt-one",proof))
        self.assertTrue(self.mfa.permits("jwt-one",fresh))
        self.now+=600
        self.assertFalse(self.mfa.permits("jwt-one",fresh))
    def test_attempt_budget_persists_and_no_secret_stored(self):
        for _ in range(5):
            with self.assertRaisesRegex(WalletError,"mfa_setup_denied"):self.make().enroll_secret("invalid")
        with self.assertRaisesRegex(WalletError,"mfa_rate_limit"):self.make().enroll_secret(self.bootstrap)
        self.now+=300
        self.assertIn("secret",self.make().enroll_secret(self.bootstrap))
        row=self.ledger.db.execute("SELECT * FROM live_wallet.admin_mfa WHERE user_id=?",(self.user,)).fetchone()
        self.assertEqual(set(row),{"user_id","enrolled","last_counter","attempt_window","attempts"})
