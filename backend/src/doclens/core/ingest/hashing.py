"""Content hashes, so re-runs only process what changed."""

import hashlib


def content_hash(markdown: str) -> str:
    """Hash cleaned text. Trailing whitespace is not a change."""
    normalised = "\n".join(line.rstrip() for line in markdown.strip().splitlines())
    return hashlib.sha256(normalised.encode()).hexdigest()
