# Security

CarbonEdge emits euro-denominated procurement recommendations, so credential
hygiene and access control are not optional. This file is the running record of
the security posture and the actions required of a human operator.

## Secrets

- **Never commit secrets.** Runtime secrets live in `.env` (gitignored) locally,
  or a platform secret manager in deployment. See `.env.example` for the contract.
- `.gitignore` blocks `.env`, `*API*KEY*`, `*credential*`, `*secret*`, `*.pem`,
  `*.key`, `ssh*cred*`, `database/`, and the quarantine folder as defence-in-depth.
- **Action required (human only — see `_QUARANTINE_secrets_rotate_me/README_ROTATE_THESE.txt`):**
  three credentials (Sybilion token, Supabase DB password, SSH login) were found
  in plaintext in a OneDrive-synced folder. Rotate all three, switch SSH to
  key-based auth, then delete the quarantine folder. They were never in git
  history (verified), but cloud-synced plaintext = compromised.

## API access control

- Every endpoint except `/health` and the `/` service banner requires
  `Authorization: Bearer <CARBONEDGE_API_KEY>`.
  Auth is disabled only when `CARBONEDGE_API_KEY` is empty (local dev). It MUST be
  set in any deployed environment.
- CORS is an env-driven allowlist (`CORS_ALLOW_ORIGINS`), never `*` alongside auth.
- The paid Sybilion submission path is rate/quantity-capped (`SYBILION_DAILY_SUBMIT_CAP`)
  so an authenticated misuse can't drain the grant; cost is bounded server-side,
  not by the response cache (callers control the request body).

## Known follow-ups

- `data/` is gitignored going forward, but historical data files are still tracked
  in git history (incl. the 62 MB Climate-TRACE dump). Decide whether to purge them
  with `git filter-repo` / BFG before making the repo public.
- The 30,864-company dataset is public Climate-TRACE corporate facility data
  (no personal PII), but confirm licensing before redistribution.
