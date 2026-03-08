# Galaxy Core

Galaxy Core is a greenfield Django-based platform intended as a modern alternative ERP framework.

## Goals

- Metadata-driven business apps
- Bench-like CLI for project/site operations
- Modern frontend shell (Vite + Tailwind + shadcn/ui)
- Multi-database support

## Current Status

Bootstrap phase:

- Django project scaffold in `web/`
- Core domain app scaffold in `apps/core`
- CLI scaffold in `coretool/`

## Quick Start (Bootstrap)

1. Install dependencies:
   - `python -m pip install -e .`
   - This triggers frontend `npm install` automatically if npm exists.
2. Run checks:
   - `coretool check`
3. Run one-shot setup:
   - `coretool setup`
4. Run dev server:
   - `coretool start`
   - or short alias: `gx start`

## New User Installer

- Open `/installer` in browser after starting Django.
- Configure:
  - `Site Name`
  - `Host Name (Domain)`
  - DB settings
  - optional migrate + nginx config generation
- Then run `coretool setup`.

## CLI Names

- `coretool` (full)
- `gx` (short)
- `galaxy` (friendly)
