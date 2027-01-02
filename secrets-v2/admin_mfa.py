"""Administrative step-up authentication: RFC 6238 TOTP, single-use counter,
durable attempt budget and short proof bound to the exact signed identity JWT.
Only the secret root and one-time setup code live in the server environment.
"""
import base64
import hashlib
import hmac
import re
import struct
import time

from wallet import WalletError

PERIOD=30
PROOF_TTL=600
MAX_ATTEMPTS=5
WINDOW_SECONDS=300

def hotp(seed,counter):
    value=hmac.new(seed,struct.pack(">Q",counter),hashlib.sha1).digest()
    offset=value[-1]&15
    n=struct.unpack(">I",value[offset:offset+4])[0]&0x7fffffff
    return f"{n%1000000:06d}"

def match_counter(seed,code,now,last):
    if not isinstance(code,str) or re.fullmatch(r"[0-9]{6}",code) is None:return None
    c=int(now)//PERIOD
    match=None
    for counter in range(max(0,c-1),c+2):
        if hmac.compare_digest(hotp(seed,counter),code) and counter>last:
            match=counter
    return match

class AdminMFA:
    def __init__(self,db,owner_id,mode,root,setup_code="",*,clock=time.time):
        self.db=db;self.owner_id=owner_id;self.mode=mode;self.clock=clock
        self.configured=isinstance(root,str) and len(root)>=32
        self.setup_code=setup_code if isinstance(setup_code,str) and len(setup_code)>=16 else ""
        root=(root if self.configured else "").encode()
        context=(mode+":"+owner_id).encode()
        self.seed=hmac.new(root,b"sad/owner/totp/v1:"+context,hashlib.sha256).digest()[:20]
        self.signing_key=hmac.new(root,b"sad/owner/proof/v1:"+context,hashlib.sha256).digest()

    def _require_config(self):
        if not self.configured:raise WalletError("mfa_not_configured",503)

    def _row(self,lock=False):
        if lock:
            self.db.execute("INSERT INTO live_wallet.admin_mfa(user_id) VALUES (?) ON CONFLICT DO NOTHING",(self.owner_id,))
        return self.db.execute("SELECT enrolled,last_counter,attempt_window,attempts FROM live_wallet.admin_mfa WHERE user_id=?"+(" FOR UPDATE" if lock else ""),(self.owner_id,)).fetchone()

    def status(self):
        self._require_config()
        row=self._row()
        return {"enrolled":bool(row and row["enrolled"]),"setup_available":bool(self.setup_code and not(row and row["enrolled"]))}

    def _budget(self,row,now):
        # Fixed five-minute windows are stored in the database, not RAM.
        window=int(now)//WINDOW_SECONDS
        attempts=row["attempts"] if row["attempt_window"]==window else 0
        if attempts>=MAX_ATTEMPTS:raise WalletError("mfa_rate_limit",429)
        self.db.execute("UPDATE live_wallet.admin_mfa SET attempt_window=?,attempts=? WHERE user_id=?",(window,attempts+1,self.owner_id))

    def _bootstrap(self,code):
        return bool(self.setup_code and isinstance(code,str) and len(code)<=512 and hmac.compare_digest(self.setup_code.encode(),code.encode()))

    def enroll_secret(self,bootstrap):
        self._require_config()
        allowed=False
        with self.db.transaction():
            row=self._row(True)
            if row["enrolled"]:raise WalletError("mfa_already_enrolled",409)
            self._budget(row,self.clock())
            allowed=self._bootstrap(bootstrap)
        # Failures commit the attempt counter before returning the error.
        if not allowed:raise WalletError("mfa_setup_denied",403)
        return {"secret":base64.b32encode(self.seed).decode().rstrip("="),"issuer":"Secrets à deux – Administration","period":PERIOD,"digits":6}

    def _sign(self,token,expires,counter):
        digest=hashlib.sha256(token.encode()).hexdigest()
        message=f"{self.mode}:{self.owner_id}:{expires}:{counter}:{digest}".encode()
        return hmac.new(self.signing_key,message,hashlib.sha256).hexdigest()

    def verify(self,token,code,bootstrap=None):
        self._require_config()
        now=int(self.clock());counter=None
        with self.db.transaction():
            row=self._row(True)
            self._budget(row,now)
            if row["enrolled"] or self._bootstrap(bootstrap):
                counter=match_counter(self.seed,code,now,row["last_counter"])
            if counter is not None:
                self.db.execute("UPDATE live_wallet.admin_mfa SET enrolled=true,last_counter=? WHERE user_id=?",(counter,self.owner_id))
        if counter is None:raise WalletError("mfa_code_invalid",403)
        expires=now+PROOF_TTL
        proof=f"{expires}.{counter}.{self._sign(token,expires,counter)}"
        return {"proof":proof,"expires_in":PROOF_TTL}

    def permits(self,token,proof):
        if not self.configured or not isinstance(proof,str) or len(proof)>150:return False
        m=re.fullmatch(r"([0-9]{1,12})\.([0-9]{1,12})\.([0-9a-f]{64})",proof)
        if not m:return False
        expiry,counter=int(m[1]),int(m[2]);now=int(self.clock())
        if not now<expiry<=now+PROOF_TTL:return False
        if not hmac.compare_digest(m[3],self._sign(token,expiry,counter)):return False
        row=self._row()
        # A new unlock invalidates all older step-up proofs (including on
        # other devices). This also stops replay after a server restart.
        return bool(row and row["enrolled"] and row["last_counter"]==counter)
