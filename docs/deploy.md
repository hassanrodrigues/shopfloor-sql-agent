# Deploying the demo (Coolify behind Cloudflare)

CI does the build and the redeploy. The steps below are the ones done by hand, in order.

**What CI does.** On every push to `main`, after the tests pass, the `publish` job in
[.github/workflows/ci.yml](../.github/workflows/ci.yml) builds the image (linux/amd64), pushes
`ghcr.io/hassanrodrigues/shopfloor-sql-agent` with the tags `latest` and the commit SHA, and calls
the Coolify deploy webhook with a POST and the `COOLIFY_TOKEN` as a Bearer token. The webhook step
is skipped while the `COOLIFY_WEBHOOK` secret does not exist. Coolify then runs
[docker-compose.prod.yml](../docker-compose.prod.yml): `db`, `seed` (loads the synthetic data on the
first start, then exits) and `app`.

## 1. Publish the first image

Push to `main` and wait for the `publish` job. The package appears in your GitHub profile, under
Packages.

## 2. Let the server pull the image

Pick one:

- **Public package (simplest).** Package settings → Change visibility → Public. The image holds
  only what the repository has (code, the data generator, the cached answers) and no secrets. If
  the repository is still private, a public image exposes its code.
- **Private package.** Create a classic token with only `read:packages`. On the server, as the user
  that runs Docker for Coolify (root), run `docker login ghcr.io -u hassanrodrigues` and paste the
  token at the prompt.

## 3. Create the resource on Coolify

1. New resource → Docker Compose, from the GitHub repository (the public repository option, or the
   GitHub App if the repository is private). Branch `main`, compose file `/docker-compose.prod.yml`.
2. Configuration → General: turn on **Preserve Repository During Deployment**. The `db` service
   mounts `db/bootstrap.sh` from the repository. Without this setting, Docker creates an empty
   directory in its place and the database starts without `factory_admin`.
3. Environment variables. Coolify lists the ones the file uses. Generate each password with
   `openssl rand -hex 24`.

   | variable | value |
   |---|---|
   | `POSTGRES_PASSWORD`, `FACTORY_ADMIN_PASSWORD`, `AGENT_RO_PASSWORD`, `DEMO_APP_PASSWORD` | new random values |
   | `ANTHROPIC_API_KEY` | the key of the demo-only workspace, which has a spending limit |
   | `API_KEY` | new random value (`POST /ask` requires it; the page does not use it) |
   | `DAILY_TOKEN_BUDGET` | for example `1000000`, about US$ 0.12 a day with Haiku |
   | `CLIENT_IP_HEADER` | `CF-Connecting-IP` (the default) |
   | `IMAGE_TAG` | empty for `latest`; a commit SHA to roll back |

   The passwords are only applied when the database is created. To change one later, change it in
   Postgres too, or delete the volume and start over (the data is synthetic).
4. Domain of the `app` service: `https://shopfloor.hassanrodrigues-ai.com:8000`. The `:8000` tells
   the proxy which container port to use; no port is published on the server. `db` and `seed` get
   no domain.
5. Deploy. Expected: `db` healthy, `seed` exited with code 0 (on the first start it prints the row
   counts, after that "Dados já carregados"), and `app` healthy. The stopped `seed` is normal.
6. Webhooks → copy the Deploy Webhook URL (`https://<coolify>/api/v1/deploy?uuid=...&force=false`).
   Since Coolify v4.7 it only accepts POST; a GET gets 405 ("This endpoint has changed to a POST
   request"). To try it by hand, with the token typed at a hidden prompt:
   `read -rs COOLIFY_TOKEN && curl -X POST -H "Authorization: Bearer $COOLIFY_TOKEN" "<webhook URL>"`.

## 4. Add the webhook to GitHub

```bash
gh secret set COOLIFY_WEBHOOK --repo hassanrodrigues/shopfloor-sql-agent
```

Paste the URL at the prompt; it never appears on the command line or in the shell history. From
then on, every push to `main` that passes CI redeploys the demo.

## 5. Cloudflare

SSL/TLS mode **Full (strict)**: Traefik gets a Let's Encrypt certificate for the domain. If the
certificate is not issued (Cloudflare error 526), use **Full** until it is, then switch back.

## 6. Test

```bash
D=https://shopfloor.hassanrodrigues-ai.com
curl -s $D/health                                    # {"status":"ok"}

# POST /ask without the key: 401
curl -s -o /dev/null -w '%{http_code}\n' -X POST -H 'Content-Type: application/json' \
  -d '{"question":"Quantas linhas existem?"}' $D/ask

# Limit per IP: 200 five times, then 429 (5 free questions per hour; about US$ 0.01)
for i in 1 2 3 4 5 6; do
  curl -s -o /dev/null -w '%{http_code}\n' -X POST -H 'Content-Type: application/json' \
    -d '{"question":"Quantas linhas a fábrica tem?"}' $D/demo/ask
done
```

- Open the page and click every ready question and the attack. They answer at once, and the usage
  of the Anthropic workspace does not change.
- Ask a free question on the page: it answers in 5 to 20 s.
- Check that the limit counts your real IP, not Cloudflare's or Traefik's. In the Coolify terminal of
  `db`, run `psql -U postgres -d factory -c "select ip, count(*) from demo.questions group by ip"`.
- Memory: `app` stays around 130 to 150 MiB of its 512 MiB.

Rollback: set `IMAGE_TAG` to an earlier commit SHA and redeploy; empty it to go back to `latest`.

## 7. Later: accept traffic from Cloudflare only

Today the Coolify panel, the root domain and the wildcard record point to the server without the
proxy, so the server's IP is public. Anyone can call it directly with a forged `CF-Connecting-IP`
and get around the per-IP limit. The daily token cap and the workspace's spending limit still bound
the cost. To close it:

1. Turn the Cloudflare proxy on for every domain of the server.
2. Copy [scripts/cloudflare_only_firewall.sh](../scripts/cloudflare_only_firewall.sh) to the server
   (`scp scripts/cloudflare_only_firewall.sh root@<server>:/usr/local/sbin/`). Review it with
   `sudo DRY_RUN=1 bash /usr/local/sbin/cloudflare_only_firewall.sh`, then apply it without
   `DRY_RUN`. It filters ports 80/443 in Docker's `DOCKER-USER` chain (ufw rules would not apply to
   Docker's published ports) and leaves SSH alone.
3. Run it again at every boot, because the rules do not survive a reboot. Use
   `/etc/systemd/system/cloudflare-only.service`:

   ```ini
   [Unit]
   Description=Ports 80/443 only from Cloudflare
   After=docker.service network-online.target
   Wants=network-online.target
   Requires=docker.service

   [Service]
   Type=oneshot
   ExecStart=/bin/bash /usr/local/sbin/cloudflare_only_firewall.sh

   [Install]
   WantedBy=multi-user.target
   ```

   Then run `sudo systemctl enable --now cloudflare-only`.
