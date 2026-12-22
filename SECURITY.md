# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.4.x   | ✅        |
| < 0.4   | ❌        |

## Reporting a vulnerability

Please report suspected vulnerabilities privately via GitHub Security Advisories
("Report a vulnerability" on the repository's Security tab) rather than a public
issue. Include:

- the affected version and component (`proof`, `dashboard`, `runners`, ...)
- a minimal reproduction (artifact directory or script)
- the impact you expect (tamper detection, path traversal, host binding, ...)

We aim to acknowledge reports within 72 hours and to publish a fix and advisory
within 30 days for confirmed issues.

## Threat model summary

See `THREAT_MODEL.md` for the full trust model. Key points:

- `verify-proof` **requires a trusted public key** (`--public-key`). Without it
  the command fails: an embedded key in `proof.json` can always be replaced by
  an attacker who re-signs the manifest.
- The hash chain covers **every file** in the artifact directory except
  `proof.json` itself. Added, removed, or edited files invalidate the chain.
- The dashboard is **read-only**, binds to `127.0.0.1` by default, rejects
  non-loopback hosts unless `--allow-non-local` is passed, validates path
  parameters against traversal, and sends a strict Content-Security-Policy.
- `standalone_verify.py` is deliberately independent of `runproof_engine`
  and requires only Python and `cryptography`.

## Known accepted risks

- **CVE-2026-137940 (Pillow 13.0.0)** is present in development environments
  only. `runproof-engine` does not depend on Pillow; it arrives transitively via
  `matplotlib`/`mlflow`. No fixed release is available on PyPI as of
  2026-12-22. Re-review when Pillow 13.1.0 ships.
