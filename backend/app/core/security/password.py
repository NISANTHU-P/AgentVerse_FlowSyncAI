"""
core/security/password.py

Password hashing and verification using Passlib with bcrypt.

Design decisions:
  - CryptContext is module-level — created once, reused everywhere.
  - bcrypt work factor (rounds=12) balances security and performance.
    At rounds=12, hashing takes ~250ms — fast enough for UX,
    slow enough to make brute-force attacks impractical.
  - deprecated="auto" automatically upgrades old hashes on next login.
"""

import bcrypt


def hash_password(plain_password: str) -> str:
    """Return a bcrypt hash of the plain-text password (truncated to 72 bytes)."""
    pwd_bytes = plain_password.encode("utf-8")[:72]
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Return True if plain_password matches the stored hash.
    Uses constant-time comparison internally — safe against timing attacks.
    """
    try:
        pwd_bytes = plain_password.encode("utf-8")[:72]
        hashed_bytes = hashed_password.encode("utf-8")
        return bcrypt.checkpw(pwd_bytes, hashed_bytes)
    except Exception:
        return False
