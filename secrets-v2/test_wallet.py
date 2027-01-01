import tempfile, unittest, concurrent.futures
from pathlib import Path
from wallet import WalletStore, WalletError

class WalletTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=str(Path(self.tmp.name)/"wallet.sqlite")
        self.store=WalletStore(self.path)
        self.token,self.owner=self.store.create()
    def tearDown(self):
        self.store.close();self.tmp.cleanup()
    def key(self,n): return f"operation-key-{n:04}"
    def test_token_random_and_hashed(self):
        token2,owner2=self.store.create()
        self.assertNotEqual(token2,self.token)
        self.assertNotEqual(owner2,self.owner)
        self.assertEqual(self.store.authorize(self.token),self.owner)
        self.assertIsNone(self.store.authorize("fake"))
        hash_value=self.store.db.execute("SELECT token_hash FROM wallets WHERE id=?",(self.owner,)).fetchone()[0]
        self.assertNotEqual(hash_value,self.token);self.assertEqual(len(hash_value),64)
        self.assertEqual(self.store.status(owner2)["balance"],0)
    def test_idempotent_topup_and_debit(self):
        for _ in range(2):self.assertEqual(self.store.credit_test(self.owner,"50",self.key(1))["balance"],50)
        with self.assertRaisesRegex(WalletError,"idempotency_conflict"):
            self.store.credit_test(self.owner,"70",self.key(1))
        for _ in range(2):self.assertEqual(self.store.redeem(self.owner,"couple",self.key(2),20)["balance"],30)
        self.assertEqual(self.store.status(self.owner)["owned"],["couple"])
        with self.assertRaisesRegex(WalletError,"already_owned"):
            self.store.redeem(self.owner,"couple",self.key(3),20)
        self.assertEqual(len(self.store.status(self.owner)["history"]),2)
    def test_insufficient_and_incorrect_price(self):
        self.store.credit_test(self.owner,"20",self.key(1))
        for price in (-1,1,False):
            with self.assertRaises(WalletError):self.store.redeem(self.owner,"couple",self.key(2),price)
        self.assertEqual(self.store.status(self.owner)["balance"],20)
        self.store.redeem(self.owner,"couple",self.key(2),20)
        with self.assertRaisesRegex(WalletError,"insufficient_coins"):
            self.store.redeem(self.owner,"mixed",self.key(3),20)
        self.assertFalse(self.store.owns(self.owner,"mixed"))
    def test_bundle_discount_and_persistence(self):
        self.store.credit_test(self.owner,"70",self.key(1))
        self.store.redeem(self.owner,"couple",self.key(2),20)
        self.assertEqual(self.store.status(self.owner)["prices"]["all"],50)
        with self.assertRaisesRegex(WalletError,"price_changed"):
            self.store.redeem(self.owner,"all",self.key(3),70)
        state=self.store.redeem(self.owner,"all",self.key(3),50)
        self.assertEqual(state["balance"],0);self.assertEqual(len(state["owned"]),4)
        second=WalletStore(self.path)
        try:
            self.assertEqual(second.authorize(self.token),self.owner)
            self.assertEqual(second.status(self.owner)["owned"],state["owned"])
            self.assertEqual(len(second.status(self.owner)["history"]),3)
            self.assertEqual(sum(r["delta"] for r in state["history"]),state["balance"])
        finally:second.close()
    def test_four_individual_purchases_never_cost_more_than_bundle(self):
        self.store.credit_test(self.owner,"70",self.key(1))
        for i,p in enumerate(("couple","mixed","men","women")):
            self.store.redeem(self.owner,p,self.key(i+2),20 if i<3 else 10)
        self.assertEqual(self.store.status(self.owner)["balance"],0)
        self.assertEqual(len(self.store.status(self.owner)["owned"]),4)
    def test_concurrent_replay_and_racing_debits(self):
        self.store.credit_test(self.owner,"20",self.key(1))
        other=WalletStore(self.path)
        try:
            with concurrent.futures.ThreadPoolExecutor(2) as ex:
                jobs=[ex.submit(x.redeem,self.owner,"couple",self.key(2),20) for x in (self.store,other)]
                for f in jobs:self.assertEqual(f.result()["balance"],0)
            self.store.credit_test(self.owner,"20",self.key(3))
            def buy(store,product,k):
                try:store.redeem(self.owner,product,self.key(k),20);return "ok"
                except WalletError as exc:return exc.code
            with concurrent.futures.ThreadPoolExecutor(2) as ex:
                a=ex.submit(buy,self.store,"mixed",4);b=ex.submit(buy,other,"men",5)
                self.assertCountEqual([a.result(),b.result()],["ok","insufficient_coins"])
            self.assertEqual(self.store.status(self.owner)["balance"],0)
            self.assertEqual(len(self.store.status(self.owner)["owned"]),2)
        finally:other.close()
    def test_recovery_rotates_access_and_preserves_wallet(self):
        self.store.credit_test(self.owner,"20",self.key(1))
        key=self.store.issue_recovery(self.owner,self.token)
        self.assertTrue(self.store.status(self.owner)["has_recovery"])
        code_hash=self.store.db.execute("SELECT code_hash FROM recovery_codes WHERE wallet_id=?",(self.owner,)).fetchone()[0]
        self.assertNotEqual(code_hash,key); self.assertEqual(len(code_hash),64)
        new_token,owner=self.store.recover(key)
        self.assertEqual(owner,self.owner); self.assertIsNone(self.store.authorize(self.token))
        self.assertEqual(self.store.authorize(new_token),self.owner)
        with self.assertRaisesRegex(WalletError,"wallet_unauthorized"):
            self.store.credit_test(owner,"20",self.key(2),self.token)
        self.assertEqual(self.store.status(owner)["balance"],20)
        new_key=self.store.issue_recovery(owner,new_token)
        with self.assertRaisesRegex(WalletError,"recovery_invalid"):self.store.recover(key)
        self.assertEqual(self.store.recover(new_key)[1],owner)

    def test_invalid_bundle_and_account_isolation(self):
        other_token,other=self.store.create()
        with self.assertRaisesRegex(WalletError,"unknown_bundle"):
            self.store.credit_test(self.owner,"999999",self.key(1))
        self.store.credit_test(other,"20",self.key(1))
        self.assertEqual(self.store.status(self.owner)["balance"],0)
        self.assertFalse(self.store.owns(self.owner,"mixed"))
        self.assertEqual(self.store.status(other)["balance"],20)
