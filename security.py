"""Password hashing with the standard library (no extra dependency).

Stored format is "salt$hash", both hex. We use PBKDF2-HMAC-SHA256 so the
database never holds a plain-text password.
"""
import binascii
import hashlib
import os

_ITERATIONS = 100_000


def hash_password(password, salt=None):
    """Return a "salt$hash" string for this password."""
    if salt is None:
        salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return binascii.hexlify(salt).decode() + "$" + binascii.hexlify(dk).decode()


def verify_password(password, stored):
    """True if password matches the stored "salt$hash" value."""
    try:
        salt_hex, hash_hex = stored.split("$")
        salt = binascii.unhexlify(salt_hex)
    except (ValueError, binascii.Error):
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return binascii.hexlify(dk).decode() == hash_hex
