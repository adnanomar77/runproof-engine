"""Ed25519 key management for RunProof Proof Integrity.

Private keys live outside the repository, by default under
``~/.runproof/keys/``. The file is created with owner-only permissions on
POSIX systems, and the key material is base64-encoded PEM. Nothing in this
module ever sends keys over the network.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

DEFAULT_KEY_DIR = Path.home() / ".runproof" / "keys"
PRIVATE_KEY_FILENAME = "ed25519_private.pem"
PUBLIC_KEY_FILENAME = "ed25519_public.pem"
REVOKED_FILENAME = "revoked.json"


class ProofKeyError(RuntimeError):
    """Raised when a key cannot be created, loaded, or used."""


@dataclass(frozen=True)
class KeyPair:
    """An Ed25519 private/public key pair."""

    private_key: Ed25519PrivateKey
    public_key: Ed25519PublicKey

    def sign(self, data: bytes) -> bytes:
        return self.private_key.sign(data)

    def public_bytes_pem(self) -> bytes:
        return self.public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def private_bytes_pem(self) -> bytes:
        return self.private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )


def generate_keypair() -> KeyPair:
    """Create a fresh Ed25519 key pair."""
    private_key = Ed25519PrivateKey.generate()
    return KeyPair(private_key=private_key, public_key=private_key.public_key())


def default_key_dir() -> Path:
    """Return the directory used for keys unless overridden."""
    override = os.environ.get("RUNPROOF_KEY_DIR")
    if override:
        return Path(override).expanduser()
    return DEFAULT_KEY_DIR


def save_keypair(pair: KeyPair, directory: Path | None = None) -> tuple[Path, Path]:
    """Persist a key pair under ``directory`` and return both paths."""
    target = (directory or default_key_dir()).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    private_path = target / PRIVATE_KEY_FILENAME
    public_path = target / PUBLIC_KEY_FILENAME
    private_path.write_bytes(pair.private_bytes_pem())
    public_path.write_bytes(pair.public_bytes_pem())
    try:
        os.chmod(private_path, 0o600)
    except OSError:
        pass
    return private_path, public_path


def load_keypair(directory: Path | None = None) -> KeyPair:
    """Load a key pair from ``directory``; raise if missing or invalid."""
    target = (directory or default_key_dir()).expanduser()
    private_path = target / PRIVATE_KEY_FILENAME
    if not private_path.exists():
        raise ProofKeyError(f"private key not found: {private_path}")
    try:
        private_key = serialization.load_pem_private_key(
            private_path.read_bytes(), password=None
        )
    except (OSError, ValueError) as error:
        raise ProofKeyError(f"cannot read private key: {error}") from error
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ProofKeyError("private key is not an Ed25519 key")
    return KeyPair(private_key=private_key, public_key=private_key.public_key())


def load_public_key(path: Path) -> Ed25519PublicKey:
    """Load an Ed25519 public key from a PEM file."""
    try:
        public_key = serialization.load_pem_public_key(path.read_bytes())
    except (OSError, ValueError) as error:
        raise ProofKeyError(f"cannot read public key: {error}") from error
    if not isinstance(public_key, Ed25519PublicKey):
        raise ProofKeyError("public key is not an Ed25519 key")
    return public_key


def ensure_keypair(directory: Path | None = None) -> KeyPair:
    """Load a key pair, generating one on first use."""
    try:
        return load_keypair(directory)
    except ProofKeyError:
        pair = generate_keypair()
        save_keypair(pair, directory)
        return pair


def key_id_from_public_pem(public_pem: str) -> str:
    """Return the 16-character key identifier for a public key PEM."""
    return hashlib.sha256(public_pem.encode("ascii")).hexdigest()[:16]


def load_revoked(path: Path) -> set[str]:
    """Load a revocation list; return an empty set if missing or unreadable."""
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    if isinstance(data, dict) and isinstance(data.get("revoked"), list):
        return {str(item) for item in data["revoked"] if isinstance(item, str)}
    if isinstance(data, list):
        return {str(item) for item in data if isinstance(item, str)}
    return set()


def add_revoked(key_id: str, path: Path) -> None:
    """Add a key_id to the revocation list stored at ``path``."""
    current = load_revoked(path)
    current.add(key_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"revoked": sorted(current)}, indent=2) + "\n",
        encoding="utf-8",
    )


def rotate_keypair(directory: Path | None = None) -> KeyPair:
    """Generate a new key pair and record the previous one as revoked."""
    target = (directory or default_key_dir()).expanduser()
    try:
        old = load_keypair(target)
        old_key_id = key_id_from_public_pem(old.public_bytes_pem().decode("ascii"))
        add_revoked(old_key_id, target / REVOKED_FILENAME)
    except ProofKeyError:
        pass
    new_pair = generate_keypair()
    save_keypair(new_pair, target)
    return new_pair
