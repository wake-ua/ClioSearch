# Continuous Deployment On `main`

This repository now includes a GitHub Actions workflow at:

- `.github/workflows/cd-main.yml`

The workflow deploys automatically on every push to `main` and can also be triggered manually from the Actions tab.

## Required GitHub Secrets

Create these repository secrets in `Settings -> Secrets and variables -> Actions`:

- `SSH_HOST`: Server host or IP.
- `SSH_PORT`: SSH port (usually `22`).
- `SSH_USER`: SSH username.
- `SSH_PRIVATE_KEY`: Private key used by GitHub Actions to connect via SSH.
- `DEPLOY_PATH`: Absolute path on the server where this repo is cloned.

## What The Workflow Runs On The Server

Inside `DEPLOY_PATH`, the workflow executes:

1. `git fetch --prune origin main`
2. `git checkout -f main`
3. `git reset --hard origin/main`
4. `docker compose up -d --build --remove-orphans`
5. `docker compose ps`

The deploy is **source-of-truth from `origin/main`**:
- Tracked local changes on the server are discarded during deploy.
- Untracked files are kept (for example local `.env` files).

## Server Requirements

- Docker and Docker Compose plugin installed.
- The repository already cloned in `DEPLOY_PATH`.
- `indexer/.env` and `search-api/.env` present on the server.
- SSH key-based login enabled for `SSH_USER`.
