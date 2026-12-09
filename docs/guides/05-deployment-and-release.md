# 05 — Deployment, Observability & Releases

Atlas isolates all deployment artifacts under `deploy/` so application code stays cloud-agnostic.

## 1. Local Full-Stack + Prometheus & Grafana

```bash
export WEBCHAT_TOKEN_SECRETS='{"k1":"replace-with-a-random-32-byte-secret"}'
docker compose -f deploy/local/compose.prod.yaml -f deploy/local/compose.observability.yaml up --build -d
```

- **Admin SPA:** `http://localhost:8080`
- **Backend API & Widget:** `http://localhost:8000`
- **Grafana (`atlas-overview`):** `http://localhost:3000`
- **Prometheus:** `http://localhost:9090`

## 2. Zero-Cost Live Demo (`$0 / month`)

Follow [deploy/free-stack/README.md](../../deploy/free-stack/README.md) to deploy:
- **Admin SPA:** Vercel (`frontend/vercel.json`)
- **Backend + Widget:** Render (`deploy/free-stack/render.yaml` pulling `ghcr.io/ziu222/assistance-chatbot-backend:latest`)
- **Database & Cache:** Supabase PostgreSQL 17 (`pgvector`) + Upstash Redis
- **Edge & WAF:** Cloudflare

## 3. AWS Production Terraform Blueprint

See [deploy/aws/README.md](../../deploy/aws/README.md) for the modular Terraform stack (`network`, `database`, `ecs`, `github-oidc`). Every PR touching `deploy/` runs `terraform fmt -check`, `terraform validate`, `tflint --recursive`, and `trivy config --severity HIGH,CRITICAL --exit-code 1` automatically via `.github/workflows/infra.yml`.

## 4. Cutting a SemVer Release

1. Synchronize all workspace manifests and lockfiles (`backend/pyproject.toml`, `backend/uv.lock`, `frontend/package.json`, `frontend/package-lock.json`, `widget/package.json`, `widget/package-lock.json`) and update `CHANGELOG.md` with a `## [X.Y.Z] - YYYY-MM-DD` section:

```bash
python3 scripts/release/bump_version.py 1.1.0
python3 scripts/release/bump_version.py --check --expected v1.1.0
python3 scripts/release/validate_tag.py --tag v1.1.0 --match-manifest --check-changelog
```

2. Merge the version bump & changelog PR into `main`, then create and push the annotated SemVer tag:

```bash
git checkout main && git pull --ff-only origin main
git tag -a v1.1.0 -m "Release v1.1.0"
git push origin v1.1.0
```

Pushing a `v*` tag triggers:
- `.github/workflows/release.yml`: validates SemVer tag, manifest/lockfile synchronization, and `CHANGELOG.md` entry, checks `loader.js <= 4 kB` gzip budget, packages `loader-v1.1.0.js`, `atlas-widget-v1.1.0.tar.gz`, version-pinned `compose.prod.yaml`, and `SHA256SUMS.txt`, and publishes a GitHub Release.
- `.github/workflows/images.yml`: pushes `:1.1.0` and `:1.1` images to GHCR with Trivy SARIF scans, SPDX SBOM artifacts, and SLSA Build Provenance attestations.
