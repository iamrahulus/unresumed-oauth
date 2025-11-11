from __future__ import annotations
from typing import Dict, Optional

# In-memory "DB" for PoC. Replace with Redis or a real DB in prod.
TOKENS: Dict[str, str] = {}          # user_login -> access_token
ETAGS: Dict[str, str] = {}           # key=url|login -> etag

def save_token(login: str, token: str) -> None:
    TOKENS[login] = token

def get_token(login: str) -> Optional[str]:
    return TOKENS.get(login)

def etag_key(login: str, url: str) -> str:
    return f"{login}|{url}"

def get_etag(login: str, url: str) -> Optional[str]:
    return ETAGS.get(etag_key(login, url))

def set_etag(login: str, url: str, etag: str) -> None:
    ETAGS[etag_key(login, url)] = etag

