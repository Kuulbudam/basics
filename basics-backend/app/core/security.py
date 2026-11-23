"""Passwords, session tokens and one-time codes. Standard library only.

scrypt with these settings uses ~16 MB of memory per hash. A rush of sign-ins
could otherwise exhaust a small server, so at most HASH_CONCURRENCY hashes run
at once per process; the rest wait their turn (a few hundred ms)."""

import base64
import hashlib
import hmac
import os
import secrets
import threading

_N, _R, _P = 2 ** 14, 8, 1
_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
_hash_slots = threading.BoundedSemaphore(int(os.getenv("BASICS_HASH_CONCURRENCY", "4")))

# A short list of the passwords attackers try first. Anything here is refused.
COMMON_PASSWORDS = frozenset("""
password password1 password12 password123 passw0rd p@ssword p@ssw0rd 12345678 123456789
1234567890 0123456789 87654321 11111111 00000000 12341234 1q2w3e4r 1qaz2wsx qwertyuiop
qwerty123 qwertyui asdfghjk asdfghjkl zxcvbnm1 iloveyou iloveyou1 sunshine princess
football baseball welcome1 welcome123 letmein1 abc12345 abcd1234 admin123 administrator
changeme trustno1 superman batman123 dragon12 monkey12 starwars whatever 12qwaszx
computer internet student1 student123 teacher1 school12 basics123 basics-demo-1
nigeria1 nigeria123 lagos123 abuja123 jesus123 godisgood blessing1 qwerty12 aa123456
""".split())


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    with _hash_slots:
        digest = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, dklen=32, maxmem=64 * 1024 * 1024
        )
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return f"scrypt${_N}${_R}${_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        n, r, p = int(n), int(r), int(p)
        if n > 2 ** 17 or r > 16 or p > 4:      # never let a stored value make us burn memory
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        with _hash_slots:
            actual = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt, n=n, r=r, p=p, dklen=len(expected), maxmem=64 * 1024 * 1024,
            )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


# A real hash of a random password, used to spend the same time when an email is unknown.
_DUMMY_HASH = None


def dummy_verify(password: str) -> None:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_urlsafe(16))
    verify_password(password or "", _DUMMY_HASH)


def is_common_password(password: str, *personal: str) -> bool:
    low = (password or "").strip().lower()
    if low in COMMON_PASSWORDS or len(set(low)) <= 2:
        return True
    for item in personal:
        item = (item or "").strip().lower()
        if item and len(item) >= 4 and (low == item or item in low and len(low) - len(item) <= 3):
            return True
    return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_code() -> str:
    return f"{secrets.randbelow(100000):05d}"


def code_hash(challenge_id: str, code: str) -> str:
    return hashlib.sha256(f"{challenge_id}:{code}".encode("utf-8")).hexdigest()


def codes_match(expected_hash: str, challenge_id: str, code: str) -> bool:
    return hmac.compare_digest(expected_hash, code_hash(challenge_id, (code or "").strip()))


def temp_password(length: int = 14) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def join_code(prefix: str = "") -> str:
    body = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
    return f"{prefix}-{body}" if prefix else body
