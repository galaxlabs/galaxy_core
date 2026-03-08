# Getting Started

## 1) Install Python dependencies

```bash
python -m pip install -e .
```

Notes:
- This package includes a post-install step that runs `npm install` in `frontend/` when npm is available.
- To skip it: `GALAXY_SKIP_FRONTEND_INSTALL=1 python -m pip install -e .`

## 2) Initialize runtime folders

```bash
coretool init
# or
gx init
```

Frappe-like folders are created:
- `apps/`
- `sites/`
- `sites/assets`
- `sites/logs`
- `config/`

## 3) Run database migrations

```bash
coretool migrate
```

Or run one-shot setup:

```bash
coretool setup
```

## 4) Start backend

```bash
coretool start
# or
gx start
```

## 5) Start frontend (separate terminal, if needed)

```bash
cd frontend
npm install
npm run dev
```

## Installer UI

- Open `http://127.0.0.1:8000/installer`
- Fill site + domain + DB info
- Optional:
  - run migrations now
  - generate nginx config under `config/nginx/sites-available/`
- Run `coretool setup`

## Environment Variables

- `GALAXY_DB_ENGINE=sqlite|postgres|mysql`
- `GALAXY_DB_NAME`
- `GALAXY_DB_USER`
- `GALAXY_DB_PASSWORD`
- `GALAXY_DB_HOST`
- `GALAXY_DB_PORT`
- `GALAXY_DEBUG=1|0`
