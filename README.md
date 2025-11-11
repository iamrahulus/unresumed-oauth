**NOTE: Localhost should be replaced by public IP of the server. 

Implements the OAuth web flow (Authorize → Callback → Token exchange) for GitHub OAuth Apps.

Stores the user’s access token in a signed session cookie (PoC) and a simple in-memory “DB” (swap for Redis/DB in prod).

Uses the token to collect repos/commits/releases/contributors/languages via the GitHub API (separate collector module).

Adds ETag caching (conditional requests) to save rate limit.

Exposes /auth/github/login, /auth/github/callback, /me, /collect endpoints.

Keeps the collector separate from any indexer/matcher code.

0) Create a GitHub OAuth App (not GitHub App)

Go to GitHub → Settings → Developer settings → OAuth Apps → New OAuth App

Use these values (for local dev):

Homepage URL: http://localhost:8000

Authorization callback URL: http://localhost:8000/auth/github/callback

Copy your Client ID and Client Secret.

Recommended scopes for this PoC:

read:user user:email (basic identity)

repo (to access private repos if the user consents; omit if you only need public)

read:org (to check repo perms under orgs; optional)

1) Project layout
unresumed-oauth/
  app/
    __init__.py
    main.py
    oauth.py
    collector.py
    storage.py
  templates/
    home.html
    authed.html
  requirements.txt
  .env.example

2) Dependencies

requirements.txt

fastapi==0.115.0
uvicorn[standard]==0.30.6
httpx==0.27.2
itsdangerous==2.2.0
python-dotenv==1.0.1
pydantic==2.9.2


Install:

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

3) Config (.env)

.env.example

GITHUB_CLIENT_ID=replace_me
GITHUB_CLIENT_SECRET=replace_me
OAUTH_REDIRECT_URI=http://localhost:8000/auth/github/callback

# Space-separated scopes. Add "repo" if you need private repos.
GITHUB_OAUTH_SCOPES=read:user user:email repo read:org

# Cookie/session config (PoC)
SESSION_SECRET=dev_super_secret_change_me
SESSION_COOKIE_NAME=unresumed_session


Copy to .env and fill in values.

uvicorn app.main:app --reload
# visit http://localhost:8000

Running Test: 
pytest -q
