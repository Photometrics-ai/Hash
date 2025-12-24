"""
ies-hash: Content-based hashing for IES photometric files.

This package provides a single source of truth for computing content-based
hashes of IES (Illuminating Engineering Society) photometric files.

The hash is computed from the canonical representation of photometric data,
ignoring all metadata (manufacturer info, test dates, [PROCESSED] timestamps, etc.).
This ensures identical photometric distributions produce identical hashes.

Usage:
    from ies_hash import compute_ies_content_hash

    hash1 = compute_ies_content_hash("path/to/fixture.ies")
    hash2 = compute_ies_content_hash("path/to/fixture_copy.ies")
    assert hash1 == hash2  # Same photometric content = same hash
"""

from .core import (
    compute_ies_content_hash,
    parse_ies_to_struct,
    canonicalize_ies_struct,
    hash_canonical_ies,
)

__all__ = [
    'compute_ies_content_hash',
    'parse_ies_to_struct',
    'canonicalize_ies_struct',
    'hash_canonical_ies',
]

__version__ = '1.0.0'
