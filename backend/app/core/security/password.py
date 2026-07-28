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

from passlib.context import CryptContext

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


def hash_password(plain_password: str) -> str:
    """Return a bcrypt hash of the plain-text password."""
    return _pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Return True if plain_password matches the stored hash.
    Uses constant-time comparison internally — safe against timing attacks.
    """
    return _pwd_context.verify(plain_password, hashed_password)
