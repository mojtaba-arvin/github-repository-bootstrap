"""Fail-closed SHA-256 verification using two independent implementations.

The primary implementation is Python's hashlib. The independent implementation
is the platform-provided sha256sum (Linux) or shasum -a 256 (macOS). No
single-implementation result is accepted when the verifier is unavailable.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path
from collections.abc import Callable
from functools import lru_cache

HASH_VALIDATION_VERSION = "1.0.0"

class HashValidationError(RuntimeError):
    """Raised when SHA-256 implementations cannot independently agree."""

    def __init__(self, message: str, *, path: str | None = None):
        super().__init__(message)
        self.path = path

def _primary_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def _verifier_command() -> list[str]:
    if shutil.which("sha256sum"):
        return ["sha256sum"]
    if shutil.which("shasum"):
        return ["shasum", "-a", "256"]
    raise HashValidationError("independent SHA-256 verifier unavailable (need sha256sum or shasum)")

def _external_sha256(data: bytes, runner: Callable = subprocess.run) -> str:
    command = _verifier_command()
    try:
        result = runner(command, input=data, capture_output=True, check=False, timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        raise HashValidationError("independent SHA-256 verifier could not execute") from exc
    if result.returncode != 0:
        raise HashValidationError("independent SHA-256 verifier failed")
    try:
        fields = result.stdout.decode("ascii", errors="strict").split()
    except UnicodeDecodeError as exc:
        raise HashValidationError("independent SHA-256 verifier returned non-ASCII output") from exc
    if not fields or len(fields[0]) != 64:
        raise HashValidationError("independent SHA-256 verifier returned malformed output")
    digest = fields[0].lower()
    if any(char not in "0123456789abcdef" for char in digest):
        raise HashValidationError("independent SHA-256 verifier returned malformed digest")
    return digest

def verified_sha256(data: bytes) -> str:
    """Return a digest only after known-answer and per-payload dual verification."""
    if not isinstance(data, bytes):
        raise TypeError("SHA-256 input must be bytes")
    expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    try:
        primary_kat = _primary_sha256(b"abc")
        external_kat = _external_sha256(b"abc")
        if primary_kat != expected or external_kat != expected:
            raise HashValidationError("SHA-256 known-answer test failed")
        primary = _primary_sha256(data)
        external = _external_sha256(data)
    except HashValidationError:
        raise
    except Exception as exc:
        raise HashValidationError("SHA-256 validation failed closed") from exc
    if primary != external:
        raise HashValidationError("primary and independent SHA-256 implementations disagree")
    return primary


@lru_cache(maxsize=1)
def verification_metadata() -> dict[str, str]:
    """Return reproducible verifier identity after independently passing the KAT."""
    expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    if _primary_sha256(b"abc") != expected or _external_sha256(b"abc") != expected:
        raise HashValidationError("SHA-256 known-answer test failed")
    command = _verifier_command()
    tool_sha = verified_sha256(Path(__file__).read_bytes())
    return {
        "version": HASH_VALIDATION_VERSION,
        "sha256": tool_sha,
        "hash_method": "hashlib.sha256+" + " ".join(command),
        "known_answer_test": "PASS",
    }


def sha256(data: bytes, path: str | None = None) -> str:
    """Return a verified digest and preserve the caller's file-path context."""
    try:
        return verified_sha256(data)
    except HashValidationError as exc:
        raise HashValidationError(str(exc), path=path) from exc
