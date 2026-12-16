# pdf-tools

A small web app for merging PDFs. You log in, drop in up to 10 PDFs, arrange their pages,
pick a quality, and download one merged PDF.

It's a FastAPI app with no database. Uploaded files are kept in a temporary directory
for a while and then deleted.

## Features

- Upload up to 10 PDFs (30 MB each) by drag and drop.
- Reorder whole documents, or expand one to reorder, remove, or preview its pages.
- Insert pages of one document between pages of another.
- Shrink the output with a quality slider. At 100, pages are copied as-is.
- Log in with a single username and password, set in the environment.

## Quick start

Install [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh/), qpdf and Ghostscript.
On macOS:

```bash
brew install uv oven-sh/bun/bun qpdf ghostscript
cp .env.example .env
```

Set your username and password in `.env` and set `SESSION_SECRET` to a long random
string (for example, the output of `openssl rand -hex 32`). From the repo root:

```bash
bun run --cwd frontend build
uv run --directory backend pdf-tools
```

Open http://localhost:8091. Rebuild after changing frontend files and restart the
server to pick up new assets or templates.

### With Docker instead

```bash
docker build -t pdf-tools .
docker run --rm -p 8091:8091 --env-file .env pdf-tools
```

## How it works

1. **Upload.** The browser sends each PDF to `POST /api/npages`. The server saves it to its
   own temporary directory, counts its pages with qpdf, and returns an upload ID and the page count.
2. **Preview.** Thumbnails and full-size pages come from `GET /api/page/{upload}/{page}`.
   Ghostscript renders them on first request, and the server reuses them after that.
3. **Merge.** `POST /api/merge` gets the page layout as a list of `(upload ID, page)` pairs
   and a quality. The server assembles the selected pages with [qpdf](https://qpdf.sourceforge.io/).
   Below quality 100, Ghostscript then re-encodes the images to make the file smaller.
4. **Cleanup.** An upload is deleted when you remove it in the UI, when it's idle for longer
   than `UPLOAD_CACHE_TTL_SECS`, when newer uploads push it out of the full cache, or when
   the server stops. The API answers `404` for a deleted upload, and the browser then
   uploads the file again from its own copy. On startup, the server clears stale uploads
   and merges from `$TMPDIR/pdf-tools` in case the previous process crashed.

All `/api/` routes need a valid session cookie. The server runs only `MAX_PDF_JOBS` PDF jobs
at once. Other requests wait for a free slot or get a `503`. Only one qpdf assembly runs
at a time to limit peak memory. Run one Uvicorn worker and one replica: the upload
index, login limits, and job queue live in memory.

## Project layout

| Path | Responsibility |
|---|---|
| `backend/src/pdf_tools/api/` | FastAPI routes, HTTP schemas, cookies, Jinja template, and app startup |
| `backend/src/pdf_tools/config/` | Environment settings |
| `backend/src/pdf_tools/domain/` | Page selection, preview batches, validation, signed sessions |
| `backend/src/pdf_tools/use_cases/` | Upload, preview, and merge workflows |
| `backend/src/pdf_tools/integrations/` | Disk cache and qpdf/Ghostscript processes |
| `frontend/src/`, `frontend/public/` | Browser JS, CSS, and static assets. Bun builds `frontend/dist/`. |
| `backend/tests/` | Unit and API integration tests |
| `k8s/`, `.github/workflows/`, `scripts/` | Deployment |

## Development

Run `prek install` once to enable the hooks. `prek run --all-files` builds the UI, runs
Ruff and ty, checks layer imports, and runs pytest. CI uses the same hooks.

To run just the tests after building the frontend:

```bash
uv run --directory backend pytest
```

`backend/scripts/check_layer_imports.py` keeps HTTP dependencies in the API and
Pydantic models in schemas and config. The domain doesn't import other layers.
Use cases can call integrations, never the reverse.

## Configuration

All settings come from environment variables (or `.env`).

| Variable | Default | Meaning |
|---|---|---|
| `APP_USERNAME`, `APP_PASSWORD` | required | The login |
| `SESSION_SECRET` | required | Key that signs session cookies. Use a long random string. |
| `BIND_ADDR` | `0.0.0.0:8091` | Address to listen on |
| `UPLOAD_CACHE_TTL_SECS` | `1200` | Uploads idle for this long are deleted |
| `EXTERNAL_PROCESS_TIMEOUT_SECS` | `120` | Time limit for one PDF job, and for waiting for a free slot |
| `MAX_PDF_JOBS` | `2` | PDF jobs that run at once. Each can use a full CPU and hundreds of MB. |
| `COOKIE_SECURE` | `auto` | `true`, `false`, or `auto` (secure when a trusted proxy reports HTTPS) |
| `TRUST_PROXY_HEADERS` | `false` | Trust `X-Forwarded-*` headers. Set it to `true` behind a reverse proxy. |
| `LOG_LEVEL` | `info` | `debug`, `info`, `warn`, or `error` |

## Deployment

Each push to `main` runs CI. If CI passes, the CD workflow builds an image, pushes it to
GHCR, and deploys it to a Kubernetes cluster with Traefik and cert-manager. If the rollout
or a smoke check of the public site fails, it rolls back. See `.github/workflows/cd.yaml`
and `k8s/` for the details.
