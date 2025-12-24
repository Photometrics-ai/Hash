# IES Content-Based Caching System

A robust caching system for expensive AI pipelines that process IES photometric files. This system uses content-based hashing to avoid recomputing results when the underlying photometric data hasn't changed, regardless of filename changes, timestamps, or metadata differences.

## Features

✓ **Content-based caching** - Hash only the photometric data that matters
✓ **Metadata-agnostic** - Ignore manufacturer info, test dates, comments, etc.
✓ **Stable hashing** - Normalized float precision, sorted keys, consistent serialization
✓ **Unit normalization** - Optional conversion to standard units (feet/meters)
✓ **Cache management** - View stats, clear cache, force recompute
✓ **Type-safe** - Clear interfaces with type hints

---

## ⚠️ IMPORTANT: Local Cache vs Production System

This hash-based caching system is for **local development** only.

**Production PTH file naming is different:**
- **Local cache (this library)**: Uses hash-based filenames (`{hash}.pth`)
- **Production training system**: Uses IES-based filenames (`{ies_name}.pth`)
- **Production uploads PTH files to S3** with IES names for inference lookup

The hash is still computed and stored in DynamoDB for deduplication in production, but it's **NOT used in the PTH filename**.

### How Each System Uses Hashing

| Aspect | Local (this library) | Production (ies-pipeline-orchestrator) |
|--------|---------------------|----------------------------------------|
| PTH filename | `abc123...def.pth` | `fixture_001.pth` |
| Hash in filename? | ✅ Yes | ❌ No |
| Hash in database? | ❌ No | ✅ Yes (DynamoDB) |
| Lookup method | By hash | By IES name |
| Purpose | Cache local training | Deduplicate training jobs |

**Both systems use the same content hashing logic**, but for different purposes!

See [SYSTEM_ARCHITECTURE.md](../SYSTEM_ARCHITECTURE.md) for the complete production workflow.

---

## Quick Start

### Basic Usage

```python
from ies_cache import get_or_create_pth_from_ies

# Define your model builder
def my_model_builder(ies_struct, device):
    """Process IES data and return a PyTorch model or state_dict."""
    # Convert IES data to tensors
    candela = torch.tensor(ies_struct['candela_values'])

    # Run your expensive AI pipeline
    model = MyAIModel()
    model.process(candela, device)

    return model.state_dict()

# Use the cache
pth_path = get_or_create_pth_from_ies(
    ies_path="lights/fixture_001.ies",
    cache_dir="cache/",
    model_builder_fn=my_model_builder,
    device="cuda",
    normalize_units_to="meters"  # Optional: normalize units
)

# Load the cached model
model_state = torch.load(pth_path)
```

### Running the Example

```bash
python ies_cache.py
```

This runs the built-in example with a dummy model builder to demonstrate cache behavior.

---

## How It Works

### 1. Content-Based Hashing

The system creates a SHA-256 hash from only the **important** photometric fields:

**Included in hash** (affects cache):
- Vertical angles
- Horizontal angles
- Candela values (intensity grid)
- Number of lamps
- Lumens per lamp
- Photometric type (A/B/C)
- Units type (with optional normalization)
- Lamp geometry

**Excluded from hash** (ignored):
- Manufacturer name
- Catalog number
- Test lab information
- Test date
- Comments and descriptions
- Filename
- File modification date

### 2. Canonicalization

Before hashing, the data is normalized:
- Arrays converted to `float64` and rounded to specified precision (default: 6 decimals)
- Units optionally converted to a standard (feet or meters)
- Fields sorted alphabetically in JSON
- Compact JSON serialization (no whitespace)

This ensures that tiny floating-point differences don't break the cache.

### 3. Cache Lookup

```
IES file → Parse → Canonicalize → Hash → <hash>.pth
                                            ↓
                                    Cache Hit? → Return path
                                            ↓
                                    Cache Miss? → Compute → Save → Return path
```

---

## Integration with Real IES Parser

The provided code includes a **stub parser** in `parse_ies_to_struct()`. You need to replace it with a real parser.

### Option 1: Using `python-ies` library

```bash
pip install python-ies
```

```python
from ies import IES

def parse_ies_to_struct(ies_path: str) -> Dict[str, Any]:
    """Parse IES file using python-ies library."""
    ies = IES(ies_path)

    return {
        # Important fields
        'vertical_angles': ies.vertical_angles,
        'horizontal_angles': ies.horizontal_angles,
        'candela_values': ies.candela_values,
        'num_lamps': ies.num_lamps,
        'lumens_per_lamp': ies.lumens_per_lamp,
        'photometric_type': ies.photometric_type,
        'units_type': ies.units_type,
        'lamp_geometry': {
            'width': ies.width,
            'length': ies.length,
            'height': ies.height
        },

        # Metadata (optional)
        'manufacturer': ies.manufacturer,
        'catalog_number': ies.catalog_number,
        'luminaire_description': ies.luminaire,
        'test_lab': ies.test_lab,
        'test_date': ies.test_date,
        'comments': ies.comments,
        'filename': os.path.basename(ies_path),
        'file_modified_date': str(os.path.getmtime(ies_path)),
    }
```

### Option 2: Custom Parser

If you have a custom IES parser, just adapt it to return the same dictionary structure:

```python
def parse_ies_to_struct(ies_path: str) -> Dict[str, Any]:
    """Parse using your custom logic."""
    data = your_custom_parser(ies_path)

    # Map to the expected structure
    return {
        'vertical_angles': data.v_angles,
        'horizontal_angles': data.h_angles,
        'candela_values': data.intensities,
        # ... etc
    }
```

---

## API Reference

### Main Functions

#### `get_or_create_pth_from_ies()`

Primary interface for cached model processing.

```python
get_or_create_pth_from_ies(
    ies_path: str,                      # Path to IES file
    cache_dir: str,                     # Cache directory
    model_builder_fn: Callable,         # Your AI pipeline function
    device: str = "cpu",                # PyTorch device
    precision: int = 6,                 # Float rounding precision
    normalize_units_to: str = None,    # 'feet' or 'meters'
    force_recompute: bool = False       # Skip cache if True
) -> str                                # Returns: path to .pth file
```

**Model builder signature:**
```python
def model_builder_fn(ies_struct: Dict[str, Any], device: str) -> Any:
    """
    Process IES data and return something to save with torch.save().

    Args:
        ies_struct: Parsed IES dictionary
        device: PyTorch device string

    Returns:
        Model state_dict, trained model, or tensor to save as .pth
    """
    pass
```

#### `compute_ies_content_hash()`

Compute hash without caching (useful for debugging).

```python
hash_value = compute_ies_content_hash(
    ies_path="light.ies",
    precision=6,
    normalize_units_to="meters"
)
# Returns: '7f3a8b2c...' (64-char SHA-256 hash)
```

#### `get_cache_stats()`

Get cache statistics.

```python
stats = get_cache_stats("cache/")
# Returns:
# {
#     'num_files': 42,
#     'total_size_bytes': 1234567,
#     'total_size_mb': 1.18,
#     'exists': True
# }
```

#### `clear_cache()`

Delete all cached .pth files.

```python
deleted_count = clear_cache(
    cache_dir="cache/",
    confirm=True  # Prompt for confirmation
)
```

---

## Advanced Usage

### Batch Processing

```python
import glob
from pathlib import Path

ies_files = glob.glob("lights/**/*.ies", recursive=True)

for ies_path in ies_files:
    print(f"Processing: {ies_path}")

    pth_path = get_or_create_pth_from_ies(
        ies_path=ies_path,
        cache_dir="cache/",
        model_builder_fn=my_model_builder,
        device="cuda",
        normalize_units_to="meters"
    )

    # Use the cached model
    process_model(pth_path)
```

### Custom Canonicalization

If you need to customize which fields affect the cache:

```python
from ies_cache import canonicalize_ies_struct, hash_canonical_ies

# Parse IES
ies_struct = parse_ies_to_struct("light.ies")

# Create custom canonical representation
canonical = canonicalize_ies_struct(ies_struct, precision=6)

# Add/remove fields as needed
canonical['my_custom_field'] = compute_something(ies_struct)
del canonical['lamp_geometry']  # Exclude geometry from hash

# Compute hash
content_hash = hash_canonical_ies(canonical)
```

### Debugging Cache Misses

If you're getting unexpected cache misses:

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# This will show:
# - Parsed IES structure
# - Canonical representation
# - Computed hash
# - Cache hit/miss details

pth_path = get_or_create_pth_from_ies(...)
```

Compare hashes:
```python
hash1 = compute_ies_content_hash("light_v1.ies", precision=6)
hash2 = compute_ies_content_hash("light_v2.ies", precision=6)

if hash1 == hash2:
    print("Files have identical photometric content")
else:
    print("Files differ in photometric data")
    print(f"Hash 1: {hash1}")
    print(f"Hash 2: {hash2}")
```

---

## Configuration Options

### Precision

Controls floating-point rounding (default: 6 decimals):

```python
# Higher precision (more sensitive to small changes)
pth_path = get_or_create_pth_from_ies(..., precision=10)

# Lower precision (more tolerant of noise)
pth_path = get_or_create_pth_from_ies(..., precision=3)
```

**Recommendation:** Use `precision=6` for most cases. Increase if you need exact matches; decrease if your IES files have noisy measurements.

### Unit Normalization

Normalize units to ensure consistent caching:

```python
# Always normalize to meters (recommended)
pth_path = get_or_create_pth_from_ies(
    ...,
    normalize_units_to="meters"
)

# Don't normalize (cache separately for feet vs meters)
pth_path = get_or_create_pth_from_ies(
    ...,
    normalize_units_to=None
)
```

**Recommendation:** Use `normalize_units_to="meters"` unless you specifically need to distinguish between unit systems.

### Force Recompute

Skip cache and always recompute:

```python
pth_path = get_or_create_pth_from_ies(
    ...,
    force_recompute=True
)
```

Useful for:
- Debugging your model builder
- Testing after algorithm changes
- Benchmarking performance

---

## Performance Considerations

### Cache Hit Performance

- **Parsing:** ~1-10ms (depends on IES size)
- **Canonicalization:** ~1-5ms
- **Hashing:** ~1-2ms
- **Total overhead:** ~10-20ms per cache hit

This is negligible compared to expensive AI processing (seconds to minutes).

### Storage

- Each `.pth` file size depends on your model
- Typical range: 1KB - 100MB per file
- Monitor with `get_cache_stats()`

### Hash Collisions

SHA-256 provides 2^256 possible hashes. The probability of a collision is astronomically low (effectively zero for practical purposes).

---

## Testing

### Verify Cache Behavior

```python
import time

def slow_model_builder(ies_struct, device):
    time.sleep(5)  # Simulate expensive computation
    return {'data': 'model'}

# First call (should take ~5 seconds)
start = time.time()
path1 = get_or_create_pth_from_ies(
    "light.ies", "cache/", slow_model_builder
)
elapsed1 = time.time() - start
print(f"First call: {elapsed1:.2f}s")  # ~5.0s

# Second call (should be instant)
start = time.time()
path2 = get_or_create_pth_from_ies(
    "light.ies", "cache/", slow_model_builder
)
elapsed2 = time.time() - start
print(f"Second call: {elapsed2:.2f}s")  # ~0.02s

assert path1 == path2
assert elapsed2 < 0.1  # Should be much faster
```

### Verify Content-Based Hashing

```python
import shutil

# Create two files with identical content
shutil.copy("original.ies", "copy_1.ies")
shutil.copy("original.ies", "copy_2.ies")

# All should use the same cache
path1 = get_or_create_pth_from_ies("original.ies", ...)
path2 = get_or_create_pth_from_ies("copy_1.ies", ...)
path3 = get_or_create_pth_from_ies("copy_2.ies", ...)

assert path1 == path2 == path3
```

---

## Dependencies

```bash
pip install numpy torch
```

Optional (for real IES parsing):
```bash
pip install python-ies
# or your preferred IES parser library
```

---

## Troubleshooting

### "Cache keeps missing even though files are identical"

**Possible causes:**
1. **Precision too high** - Lower the `precision` parameter
2. **Unit differences** - Enable `normalize_units_to`
3. **Parser inconsistency** - Ensure your parser returns consistent data types
4. **Floating-point noise** - Check if your IES files have measurement noise

**Debug:**
```python
# Compare canonical representations
from ies_cache import parse_ies_to_struct, canonicalize_ies_struct
import json

canon1 = canonicalize_ies_struct(parse_ies_to_struct("file1.ies"))
canon2 = canonicalize_ies_struct(parse_ies_to_struct("file2.ies"))

print(json.dumps(canon1, indent=2))
print(json.dumps(canon2, indent=2))

# Find differences
for key in canon1:
    if canon1[key] != canon2[key]:
        print(f"Difference in {key}:")
        print(f"  File 1: {canon1[key]}")
        print(f"  File 2: {canon2[key]}")
```

### "Model builder function not being called"

This means you're hitting the cache! Check:
```python
stats = get_cache_stats("cache/")
print(f"Cached files: {stats['num_files']}")

# To force recomputation:
get_or_create_pth_from_ies(..., force_recompute=True)
```

### "Cache directory filling up"

```python
# Check size
stats = get_cache_stats("cache/")
print(f"Cache size: {stats['total_size_mb']:.1f} MB")

# Clear if needed
clear_cache("cache/", confirm=True)
```

---

## License

This is example code provided for your project. Modify as needed!

---

## Next Steps

1. **Replace the stub parser** with your real IES parser
2. **Implement your model_builder_fn** with your actual AI pipeline
3. **Test with real IES files** to verify cache behavior
4. **Adjust precision/normalization** based on your data characteristics
5. **Monitor cache performance** and storage usage

Happy caching! 🚀
