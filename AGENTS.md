# AGENTS.md

WhoYaGot: pick one of two players, over and over, and the ratings build a global and a personal ranking. NFL, NBA, NHL, MLB, Premier League and golf; more leagues come by adding a source adapter. Web app plus a Capacitor Android build.

Project status, goals and the open to-do list live in [IDEA.md](IDEA.md). The IdeaBRD tracker app reads and writes that file, so keep its YAML frontmatter (`status`, `progress`) and the `## Todos` checkbox list format intact when you edit it, and tick or add to-dos there when your change completes or creates one.

## Stack

- Backend: Python 3.12, FastAPI, SQLAlchemy 2 (sync), psycopg2, PyJWT, google-auth. Pinned in `backend/requirements.txt` (no pyproject). SQLite by default for dev, Postgres (CNPG) in prod.
- Frontend: React 18 + TypeScript + Vite 6 + Tailwind, TanStack Query, axios. Capacitor 6 for Android (`frontend/android/`, generated project).
- Containers: `ncging/whoyagot-api` (uvicorn :8000) and `ncging/whoyagot-web` (nginx :8080, serves SPA, proxies `/api`).
- Deploy: Helm chart `helm/whoyagot`, Argo CD, External Secrets + OpenBao, Traefik.
- Player data: NFL from the NFL-API service (`NFL_API_URL`); the rest from public feeds with no key: MLB Stats API, NHL web API, ESPN (NBA, golf photos), Fantasy Premier League, Official World Golf Ranking.

## Layout

- `backend/app/main.py`: FastAPI app. Runs from inside `backend/app/`; modules import as top-level `api.*`, `services.*`, `database.*`.
- `backend/app/api/`: routers (leagues, matchups, picks, players, rankings, auth, admin).
- `backend/app/services/`: `elo.py`, `matchmaking.py`, `settling.py`, `security.py` (Google token verify, JWT), `sync.py`, `sources/` (`base.py`, an adapter per league, `colours.py`).
- `backend/app/database/`: `models.py`, `session.py`, `migrate.py` (adds missing nullable columns; no Alembic).
- `backend/app/scripts/sync_players.py`: roster sync CLI.
- `backend/app/tests/`: pytest suite (in-memory SQLite fixtures in `conftest.py`).
- `frontend/src/`: `pages/`, `components/`, `api/` (client, hooks, types), `lib/` (auth, runtime config, export formats).
- `frontend/nginx/`: `default.conf` and `40-whoyagot-config.sh`, which writes `config.js` from env at container start.
- `helm/whoyagot/`: API + web Deployments, Services, Ingress, middleware, CNPG cluster, ExternalSecrets, per-league sync CronJob.
- `docker-compose.yml`: Postgres (host port 5433) + api (:8000) + web (:8080).

## Setup

Env var names are documented in `backend/.env.example` (`DATABASE_URL`, `GOOGLE_CLIENT_IDS`, `JWT_SECRET`, `ADMIN_TOKEN`, `NFL_API_URL`, `NFL_SEASON`, `NFL_POOL_STATUSES`, `CORS_ORIGINS`) and `frontend/.env.example` (`VITE_API_URL`, `VITE_GOOGLE_CLIENT_ID`, `VITE_DEV_API`). Everything has dev defaults in `backend/app/config.py`; Google sign-in is optional (anonymous voting works without it).

## Run locally

```bash
# backend (SQLite, no Postgres needed)
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd app && ../.venv/bin/python scripts/sync_players.py --league nfl
../.venv/bin/uvicorn main:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev      # :5173, proxies /api to :8000

# or the full stack
docker compose up --build                      # site on :8080
docker compose exec api python scripts/sync_players.py --league nfl
```

## Test

```bash
cd backend/app && python -m pytest tests/ -v --tb=short   # what ci.yaml runs
cd frontend && npm run build                               # tsc && vite build: the only frontend check
```

No frontend unit tests and no lint step. CI (`ci.yaml`) runs both on PRs and pushes to `main`.

## Build

- `docker build backend` / `docker build frontend`. The web image is environment-agnostic: `API_UPSTREAM`, `PUBLIC_API_URL`, `GOOGLE_CLIENT_ID` are injected into `config.js` at start-up.
- Android: `cd frontend && npm run android:sync` (needs `VITE_API_URL` in `.env` and `VITE_GOOGLE_CLIENT_ID` exported), then `npm run android:open` or `cd android && ./gradlew assembleDebug`.

## Deploy

- `containers.yaml` (push to `main` touching `backend/**` or `frontend/**`): calls `ci.yaml`, builds both images, starts them and checks `/healthz`, `/api/health`, `config.js` injection and the SPA shell, then pushes `:latest`, `:YYYY-MM-DD.HH.MM` and `:<sha>`, and commits the new tags into `helm/whoyagot/values.yaml`. Argo CD watches the chart, so that commit is the deploy. The commit touches only `helm/`, which doesn't retrigger the workflow.
- The Argo CD Application itself isn't in this repo. The chart is one Application; sync waves: secrets `-1`, DB `0`, workloads `1`, sync CronJob `2`.
- OpenBao path `whoyagot`: `jwt_secret`, `admin_token`, `dbuser`/`dbpassw`, `dbsu`/`dbsupassw`. `googleClientId` is a public value in `values.yaml`; extra accepted client IDs go in `extraGoogleClientIds`.
- Nightly sync CronJob per league in `sync.leagues`, which also refits every rating; also `POST /admin/sync?league=` with `X-Admin-Token`.
- Android: `android.yaml` builds a debug APK on every run; `v*` tags build a signed AAB + APK and attach them to the release (needs `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` secrets and the `PUBLIC_API_URL` repo variable). The version comes from the tag.

## Conventions

- Image tags in `values.yaml` are CI-owned and must stay on one line with the repo (`image: docker.io/ncging/whoyagot-api:<tag>`) or the CI `sed` fails.
- Schema: `create_all` plus `database/migrate.py`, which only adds nullable, unindexed columns listed in `ADDED_COLUMNS`. Anything beyond that (drop, rename, type change, index) means adopting a real migration tool.
- New league = implement `PlayerSource` in `services/sources/`, `register()` it and import it in `sources/__init__.py`. No schema or frontend changes should be needed.
- Backend deps are exact pins in `requirements.txt`.

## Gotchas

- Ratings are fitted to the picks on record (`services/elo.py`): save a vote before calling `record_result`, and call `replay` after removing or reversing one.
- A feed that fails part way must raise, not return fewer players: anyone missing is deactivated.
- The sync derives the season from the date (league year turns over in March); upstream's default is the last *completed* season. `NFL_SEASON` / `api.nflSeason` pins it. An empty upstream answer aborts the sync instead of deactivating everyone.
- Players who leave a roster are deactivated, not deleted.
- Android signs in against the *web* OAuth client (it lands in `aud`). Native sign-in never works in CI debug APKs because each run uses a throwaway keystore whose SHA-1 isn't registered.
- `VITE_GOOGLE_CLIENT_ID` must be exported for `cap sync`; `capacitor.config.ts` runs as a separate Node process and doesn't read `.env`.
- The Android webview origin `https://localhost` must stay in `CORS_ORIGINS`.

## Other docs

- [README.md](README.md): how matchmaking/Elo work, run instructions, containers, CI, deploy, Google and Android sign-in, API table, adding a league.
