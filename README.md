# ies-hash

Content-based hashing for IES photometric files.

## Overview

This package provides a single source of truth for computing content-based hashes of IES (Illuminating Engineering Society) photometric files.

The hash is computed from the canonical representation of photometric data, ignoring all metadata. This ensures identical photometric distributions produce identical hashes, regardless of:

- Filename or file path
- Metadata (manufacturer, test date, comments, `[PROCESSED]` timestamp)
- Whitespace or formatting differences

## Installation

```bash
pip install ies-hash
```

Or install from source:

```bash
git clone https://github.com/Photometrics-ai/Hash.git
cd Hash
pip install -e .
```

## Usage

```python
from ies_hash import compute_ies_content_hash

# Compute hash of an IES file
hash_value = compute_ies_content_hash("path/to/fixture.ies")

# Same photometric content = same hash (regardless of filename)
hash1 = compute_ies_content_hash("fixture_v1.ies")
hash2 = compute_ies_content_hash("COMPLETELY_DIFFERENT_NAME.ies")
assert hash1 == hash2  # True if photometric data is identical
```

## How It Works

1. **Parse**: Read IES file and extract structured data
2. **Canonicalize**: Normalize to canonical form (precision, units)
3. **Hash**: SHA-256 of canonical JSON representation

### Fields Included in Hash

Only photometric data affects the hash:
- Vertical angles, horizontal angles, candela values
- Number of lamps, lumens per lamp, candela multiplier
- Photometric type, units type, lamp geometry
- Ballast factor, input watts, tilt data

### Fields Excluded from Hash

All metadata is ignored:
- `[KEYWORD]` headers (manufacturer, test date, catalog number, etc.)
- `[PROCESSED]` timestamp lines
- Filename and file modification date

## API Reference

### `compute_ies_content_hash(ies_path, precision=6, normalize_units_to=None)`

Main entry point. Parse, canonicalize, and hash an IES file.

**Args:**
- `ies_path`: Path to IES file
- `precision`: Decimal places for rounding (default: 6)
- `normalize_units_to`: Optional unit normalization ('feet' or 'meters')

**Returns:** 64-character hexadecimal SHA-256 hash

### `parse_ies_to_struct(ies_path)`

Parse an IES file into a structured dictionary.

### `canonicalize_ies_struct(ies_struct, precision=6, normalize_units_to=None)`

Create canonical representation for stable hashing.

### `hash_canonical_ies(canonical)`

Compute SHA-256 hash of canonical dictionary.

## License

MIT
