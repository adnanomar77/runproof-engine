# Threat Model

This document describes what RunProof Proof Integrity protects against, what
it explicitly does **not** protect against, and where the trust anchors are.

## Assets

1. **Artifact integrity** — `manifest.json`, `provenance.json`, `integrity.json`,
   and every file under `inputs/`, `outputs/`, `environment/`, `execution/`.
2. **Authenticity of an artifact** — proof that the artifact was signed by the
   holder of a specific Ed25519 private key.
3. **Non-repudiation of the chain** — the ordered hash chain cannot be reordered
   or truncated without detection.

## Trust anchors

| Anchor | Where it lives | Who controls it |
|--------|----------------|-----------------|
| Signing private key | `~/.runproof/keys/ed25519_private.pem` (override with `RUNPROOF_KEY_DIR`) | The user who signs |
| Trusted public key | Supplied explicitly with `--public-key` at verification time | The verifier |

**Critical rule:** verification without a trusted public key is refused. A key
embedded inside `proof.json` proves only internal consistency, because any
attacker can generate their own key pair and re-sign a modified manifest.

## What Proof Integrity prevents

- Silent edits to any covered file (manifest, provenance, integrity, inputs,
  outputs, environment, execution traces). The chain breaks at the first
  modified entry.
- Deletion or reordering of chain entries.
- Adding new files to the artifact (uncovered files are reported as errors).
- Replacing the proof with one signed by a different key, **provided** the
  verifier supplies the expected public key.
- Truncating the chain (chain_root mismatch).

## What it does NOT prevent

- **Compromise of the private key.** Anyone holding the private key can sign
  arbitrary artifacts. Key storage and rotation are the user's responsibility.
- **A malicious signer.** The proof establishes *who signed*, not that the
  signed content is correct or benign.
- **Non-determinism of the recorded run.** Signing does not make a run
  reproducible; that is the job of environment lock and replay.
- **Side-channel or memory attacks** against the verifier process.
- **Downgrade attacks** where a verifier is tricked into using an outdated
  public key without a revocation mechanism.
- **SLSA compliance.** A signature and hash chain are not a full supply-chain
  attestation. RunProof does not claim any SLSA level.

## Dashboard threat model

- Listens on `127.0.0.1` by default. Non-loopback hosts require
  `--allow-non-local` and print an explicit warning.
- Read-only: no endpoint mutates artifacts or executes user code.
- Path parameters are resolved and checked with `is_relative_to(root)` before
  use (CWE-22).
- `TrustedHostMiddleware` restricts the `Host` header to loopback names.
- A strict CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and
  `Referrer-Policy: no-referrer` are sent on every response.
- **Not protected:** there is no authentication. Do not expose the dashboard on
  an untrusted network.

## Out of scope

- Multi-user key management, revocation lists, key rotation automation.
- Notarization or timestamps from a trusted authority (TSP/RFC 3161).
- Defense against a compromised host operating system or Python runtime.
