from __future__ import annotations
from typing import AsyncIterator, Dict, Iterable, List, Optional, Tuple
import re

import httpx

from .storage import get_etag, set_etag

GITHUB_API = "https://api.github.com"
DEFAULT_PER_PAGE = 100

async def _aget(client: httpx.AsyncClient, url: str, token: str, login: str) -> dict | list | None:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    # ETag
    et = get_etag(login, url)
    if et:
        headers["If-None-Match"] = et

    r = await client.get(url, headers=headers)
    if r.status_code == 304:
        return None  # unchanged
    r.raise_for_status()

    etag = r.headers.get("ETag")
    if etag:
        set_etag(login, url, etag)

    return r.json()

async def _aget_paginated(client: httpx.AsyncClient, url: str, token: str, login: str, params: dict | None = None) -> AsyncIterator[dict]:
    page = 1
    while True:
        p = {"per_page": str(DEFAULT_PER_PAGE), "page": str(page)}
        if params:
            p.update(params)
        data = await _aget(client, url, token, login)
        if data is None:
            break
        if isinstance(data, list):
            if not data:
                break
            for item in data:
                yield item
        else:
            yield data
            break
        page += 1

def _owner_repo_from_url(s: str) -> tuple[str, str]:
    m = re.search(r"github\.com/([^/]+)/([^/]+)", s)
    if m:
        return m.group(1), m.group(2)
    if "/" in s:
        parts = s.split("/")
        if len(parts) == 2:
            return parts[0], parts[1]
    raise ValueError(f"Cannot parse repo from: {s}")

async def collect_user_owned(login: str, token: str) -> List[dict]:
    out: List[dict] = []
    async with httpx.AsyncClient(timeout=30) as client:
        # owned repos
        url = f"{GITHUB_API}/users/{login}/repos?type=owner&sort=pushed&per_page=100"
        r = await _aget(client, url, token, login)
        repos = r or []
        for repo in repos:
            out.append(await collect_one_repo(client, token, login, repo["owner"]["login"], repo["name"]))
    return out

async def collect_explicit_repos(repos: List[str], token: str, candidate_login: Optional[str]) -> List[dict]:
    out: List[dict] = []
    async with httpx.AsyncClient(timeout=30) as client:
        for r in repos:
            owner, name = _owner_repo_from_url(r)
            out.append(await collect_one_repo(client, token, candidate_login or owner, owner, name))
    return out

async def collect_one_repo(client: httpx.AsyncClient, token: str, candidate_login: Optional[str], owner: str, repo: str) -> dict:
    base = f"{GITHUB_API}/repos/{owner}/{repo}"
    meta = await _aget(client, base, token, owner) or {}
    langs = await _aget(client, f"{base}/languages", token, owner) or {}
    releases = await _aget(client, f"{base}/releases", token, owner) or []
    contributors = await _aget(client, f"{base}/contributors", token, owner) or []
    commits = await _aget(client, f"{base}/commits?per_page=100", token, owner) or []
    # permissions (push/admin)
    perm_meta = await _aget(client, base, token, owner) or {}
    permissions = perm_meta.get("permissions") or {}

    authored = []
    total = len(commits)
    if candidate_login:
        for c in commits[:200]:
            a = (c.get("author") or {}).get("login")
            m = (c.get("committer") or {}).get("login")
            if a == candidate_login or m == candidate_login:
                commit = c.get("commit") or {}
                ver = (commit.get("verification") or {})
                authored.append({
                    "sha": c.get("sha"),
                    "author_login": a,
                    "committer_login": m,
                    "verified": bool(ver.get("verified")),
                    "message_preview": (commit.get("message") or "")[:120],
                    "date": (commit.get("author") or {}).get("date"),
                })

    def exists(path: str) -> bool:
        # we treat 200 as exists, 404 as missing; avoid throwing
        try:
            u = f"{base}/contents/{path}"
            # Don't use cached ETAG here for simplicity
            _ = client.get(u, headers={"Authorization": f"Bearer {token}",
                                       "Accept": "application/vnd.github+json"}).status_code
            return _ == 200
        except Exception:
            return False

    has_ci = any(exists(p) for p in [".github/workflows", ".circleci/config.yml", ".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile"])

    record = {
        "adapter": "github",
        "owner": owner,
        "repo": repo,
        "repo_id": meta.get("id"),
        "private": bool(meta.get("private")),
        "fork": bool(meta.get("fork")),
        "archived": bool(meta.get("archived")),
        "created_at": meta.get("created_at"),
        "pushed_at": meta.get("pushed_at"),
        "updated_at": meta.get("updated_at"),
        "default_branch": meta.get("default_branch"),
        "description": meta.get("description"),
        "license": (meta.get("license") or {}).get("spdx_id") if meta.get("license") else None,
        "topics": meta.get("topics") or [],
        "homepage": meta.get("homepage"),
        "size_kb": meta.get("size"),
        "stars": meta.get("stargazers_count") or 0,
        "forks": meta.get("forks_count") or 0,
        "watchers": meta.get("subscribers_count") or 0,
        "open_issues": meta.get("open_issues_count") or 0,
        "languages": {"bytes_by_language": langs or {}},
        "latest_release": ({"tag_name": (releases[0] or {}).get("tag_name"),
                            "assets": [{"name": a["name"], "download_count": a["download_count"]} for a in (releases[0] or {}).get("assets", [])]}
                           if releases else None),
        "contributors": [{"login": c.get("login"), "contributions": c.get("contributions", 0)} for c in contributors],
        "commits_sample": authored,
        "candidate_login": candidate_login,
        "percent_commits_by_candidate": round(100.0 * len(authored) / total, 2) if total else None,
        "candidate_has_push_access": bool(permissions.get("push") or permissions.get("admin")),
        "has_ci_indicators": has_ci,
    }
    return record

