import secrets
import string

# In-memory store: short code -> original URL.
# Swap this for PostgreSQL (+ Redis cache) later.
urls: dict[str, str] = {}

ALPHABET = string.ascii_letters + string.digits  # base62
CODE_LENGTH = 7


def generate_code() -> str:
    while True:
        # Generating a CODE_LENGTH random code using secrets
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        if code not in urls:
            return code


def create_short_link(url: str) -> str:
    """Store the URL under a new unique code and return the code."""
    code = generate_code()
    urls[code] = url
    return code


def get_original_url(code: str) -> str | None:
    """Return the original URL for a code, or None if it doesn't exist."""
    return urls.get(code)
