# PDF Tools

A self-hosted web app for merging PDFs. Preview, reorder, or remove pages
before downloading the result. The server stores uploads temporarily on disk
and needs no database.

## Setup

From the repository root, copy the example configuration:

```sh
cp .env.example .env
```

Set `APP_USERNAME` and `APP_PASSWORD` in `.env`. For `SESSION_SECRET`, use the
output of `openssl rand -hex 32`.

Choose one of the options below, then sign in at <http://localhost:8091>.

### Docker

```sh
docker build -t pdf-tools .
docker run --rm -p 127.0.0.1:8091:8091 --env-file .env pdf-tools
```

### Local development

Install [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh/), qpdf, and Ghostscript.

```sh
bun run --cwd frontend build
uv run --directory backend pdf-tools
```

Rebuild after frontend changes. Restart the server after rebuilding or editing templates.

Run all checks with [prek](https://prek.j178.dev/):

```sh
prek run --all-files
```

## Deployment

Run one worker in one replica. The upload index, login limits, and job queue
live in memory. See [settings](backend/src/pdf_tools/config/settings.py) for
configuration defaults and [k8s/](k8s/) for deployment examples.
