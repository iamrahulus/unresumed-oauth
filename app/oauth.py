from __future__ import annotations
import os, secrets, time
from typing import Optional
from urllib.parse import urlencode

import httpx
from itsdangerous import URLSafeSerializer

from dotenv import load_dotenv
load_dotenv()

def _get_cfg():
    return {
        "CLIENT_ID":     os.getenv("GITHUB_CLIENT_ID", ""),
        "CLIENT_SECRET": os.getenv("GITHUB_CLIENT_SECRET", ""),
        "REDIRECT_URI":  os.getenv("OAUTH_REDIRECT_URI", "http://localhost:8000/auth/github/callback"),
        "SCOPES":        os.getenv("GITHUB_OAUTH_SCOPES", "read:user user:email").split(),
        "SESSION_SECRET":os.getenv("SESSION_SECRET", "change_me"),
        "SESSION_COOKIE":os.getenv("SESSION_COOKIE_NAME", "unresumed_session"),
    }

def _signer():
    return URLSafeSerializer(_get_cfg()["SESSION_SECRET"], salt="unresumed.oauth.state")
 



GITHUB_AUTH_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API = "https://api.github.com"

CLIENT_ID = os.getenv("GITHUB_CLIENT_ID", "")
CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET", "")
REDIRECT_URI = os.getenv("OAUTH_REDIRECT_URI", "http://localhost:8000/auth/github/callback")
SCOPES = os.getenv("GITHUB_OAUTH_SCOPES", "read:user user:email").split()

SESSION_SECRET = os.getenv("SESSION_SECRET", "change_me")
SESSION_COOKIE = os.getenv("SESSION_COOKIE_NAME", "unresumed_session")

_signer = URLSafeSerializer(SESSION_SECRET, salt="unresumed.oauth.state")

def make_login_redirect(next_path: str = "/authed", override_redirect_uri: Optional[str] = None) -> str:
    """
    Build the /authorize URL with a signed state.
    """
    cfg = _get_cfg()

    state = _signer.dumps({"nonce": secrets.token_urlsafe(16), "ts": int(time.time()), "next": next_path})
    params = {
        "client_id": cfg["CLIENT_ID"],
        "redirect_uri": override_redirect_uri or cfg["REDIRECT_URI"],
        "scope": " ".join(cfg["SCOPES"]),
        "state": state,
        "allow_signup": "true",
        "redirect_uri": REDIRECT_URI,
        "scope": " ".join(SCOPES),
        "state": state,
        "allow_signup": "true",
    }
    return f"{GITHUB_AUTH_URL}?{urlencode(params)}"

def verify_state(state: str) -> dict:
    data = _signer.loads(state)
    # you can add expiry checks here (e.g., 5 minutes)
    return data

async def exchange_code_for_token(code: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        headers = {"Accept": "application/json"}
        payload = {
            "client_id": _get_cfg()["CLIENT_ID"],
            "client_secret": _get_cfg()["CLIENT_SECRET"],
            "code": code,
            "redirect_uri": _get_cfg()["REDIRECT_URI"],
        }
        r = await client.post(GITHUB_TOKEN_URL, data=payload, headers=headers)
        r.raise_for_status()
        token = r.json().get("access_token")
        if not token:
            raise RuntimeError("No access_token in token exchange")
        return token

async def get_user_profile(token: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"{GITHUB_API}/user", headers={"Authorization": f"Bearer {token}",
                                                            "Accept": "application/vnd.github+json"})
        r.raise_for_status()
        user = r.json()
        # optional: fetch email
        try:
            r2 = await client.get(f"{GITHUB_API}/user/emails", headers={"Authorization": f"Bearer {token}",
                                                                        "Accept": "application/vnd.github+json"})
            if r2.status_code == 200:
                emails = r2.json()
                primary = next((e for e in emails if e.get("primary")), None)
                if primary:
                    user["primary_email"] = primary.get("email")
        except Exception:
            pass
        return user

