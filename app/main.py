from __future__ import annotations
import os
from typing import Optional, List

from fastapi import FastAPI, Request, Response, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from dotenv import load_dotenv

from .oauth import make_login_redirect, verify_state, exchange_code_for_token, get_user_profile, SESSION_COOKIE
from .storage import save_token, get_token
from .collector import collect_user_owned, collect_explicit_repos
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Unresumed – GitHub OAuth Collector")
templates = Jinja2Templates(directory="templates")


#SESSION_COOKIE = _get_cfg()["SESSION_COOKIE"]
# --- very simple cookie session: store 'login' only in cookie (signed via infra like CloudFront in prod)
def get_login_from_cookie(request: Request) -> Optional[str]:
    return request.cookies.get(SESSION_COOKIE)

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    login = get_login_from_cookie(request)
    if not login:
        return templates.TemplateResponse("home.html", {"request": request})
    # if authed, show authed page
    token = get_token(login)
    profile = {}  # we could fetch on demand; keep minimal here
    return templates.TemplateResponse("authed.html", {"request": request, "login": login, "name": profile.get("name",""), "email": profile.get("primary_email","")})

@app.get("/auth/github/login")
async def auth_login(request: Request, next: str = "/authed"):
    # Build exact callback URL (host/port) to avoid mismatch issues
    callback_url = request.url_for("auth_callback")
    return RedirectResponse(make_login_redirect(next, override_redirect_uri=str(callback_url)))


@app.get("/auth/github/callback")
async def auth_callback(code: str, state: str, response: Response):
    data = verify_state(state)
    token = await exchange_code_for_token(code)
    # get profile with token
    profile = await get_user_profile(token)
    login = profile.get("login")
    if not login:
        return JSONResponse({"error": "no login from GitHub"}, status_code=400)
    save_token(login, token)
    # set cookie for PoC
    response = RedirectResponse(url=data.get("next", "/authed"))
    response.set_cookie(SESSION_COOKIE, login, httponly=True, samesite="lax")  # secure=True behind TLS
    return response

@app.get("/authed", response_class=HTMLResponse)
async def authed(request: Request):
    login = get_login_from_cookie(request)
    if not login:
        return RedirectResponse("/")
    token = get_token(login)
    prof = await get_user_profile(token) if token else {}
    return templates.TemplateResponse("authed.html", {"request": request, "login": login, "name": prof.get("name",""), "email": prof.get("primary_email","")})

@app.get("/me")
async def me(request: Request):
    login = get_login_from_cookie(request)
    if not login:
        return JSONResponse({"error": "not authed"}, status_code=401)
    token = get_token(login)
    prof = await get_user_profile(token) if token else {}
    return prof

@app.post("/collect")
async def collect(request: Request, mode: str = Form("user"), repos: str = Form("")):
    login = get_login_from_cookie(request)
    if not login:
        return JSONResponse({"error": "not authed"}, status_code=401)
    token = get_token(login)
    if not token:
        return JSONResponse({"error": "no token"}, status_code=401)

    if mode == "user":
        records = await collect_user_owned(login, token)
    else:
        repo_list = [s.strip() for s in repos.split(",") if s.strip()]
        if not repo_list:
            return JSONResponse({"error": "no repos provided"}, status_code=400)
        records = await collect_explicit_repos(repo_list, token, candidate_login=login)

    return {"login": login, "count": len(records), "records": records}

