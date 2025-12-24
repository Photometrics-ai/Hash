"""
Content-based caching system for IES photometric file processing.

This module implements a cache that:
1. Parses IES files into structured data
2. Canonicalizes the data (keeps only photometric content, not metadata)
3. Hashes the canonical representation to create a unique cache key
4. Stores/retrieves .pth files based on content hash, not filename

This ensures that IES files with identical photometric data but different
metadata, filenames, or timestamps reuse cached results.
"""

import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Callable, Dict, Any, Optional
import numpy as np
import torch


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ==============================================================================
# IES Parsing (Interface + Stub Implementation)
# ==============================================================================

def parse_ies_to_struct(ies_path: str) -> Dict[str, Any]:
    """
    Parse an IES file into a structured dictionary.

    Implements ANSI/IESNA LM-63-2002 standard parsing.
    Extracts all photometric data and metadata from the IES file.

    Args:
        ies_path: Path to the IES file

    Returns:
        Dictionary containing parsed IES data with the following structure:
        {
            # === IMPORTANT FIELDS (affect cache key) ===
            'version': str,                            # e.g., 'IESNA:LM-63-2002'
            'tilt': str,                               # 'NONE', 'INCLUDE', or filename
            'tilt_data': dict or None,                 # Tilt angles/multipliers if INCLUDE
            'vertical_angles': np.ndarray,             # Vertical angle grid
            'horizontal_angles': np.ndarray,           # Horizontal angle grid
            'candela_values': np.ndarray,              # 2D intensity distribution
            'num_lamps': int,                          # Number of lamps
            'lumens_per_lamp': float,                  # Lumens rating
            'candela_multiplier': float,               # Multiplying factor
            'photometric_type': int,                   # 1=Type C, 2=Type B, 3=Type A
            'units_type': int,                         # 1=feet, 2=meters
            'lamp_geometry': dict,                     # width, length, height
            'ballast_factor': float,                   # Ballast factor
            'input_watts': float,                      # Input watts

            # === NON-IMPORTANT FIELDS (ignored for caching) ===
            'metadata': dict,                          # All [KEYWORD] metadata
            'filename': str,                           # Original filename
            'file_modified_date': str,                 # File modification timestamp
        }
    """
    logger.info(f"Parsing IES file: {ies_path}")

    with open(ies_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    # Parse line by line
    line_idx = 0

    # Line 1: Version
    version = lines[line_idx].strip()
    line_idx += 1
    logger.debug(f"Version: {version}")

    # Lines 2+: Keywords (metadata in brackets) until TILT=
    metadata = {}
    while line_idx < len(lines):
        line = lines[line_idx].strip()

        # Check if this is the TILT line
        if line.startswith('TILT='):
            break

        # Parse keyword lines [KEYWORD] data
        if line.startswith('[') and ']' in line:
            keyword_end = line.index(']')
            keyword = line[1:keyword_end]
            data = line[keyword_end + 1:].strip()

            # Handle [MORE] keyword (continuation)
            if keyword == 'MORE' and metadata:
                last_key = list(metadata.keys())[-1]
                metadata[last_key] += ' ' + data
            else:
                metadata[keyword] = data

        line_idx += 1

    logger.debug(f"Parsed {len(metadata)} metadata fields")

    # TILT line
    tilt_line = lines[line_idx].strip()
    tilt = tilt_line.replace('TILT=', '')
    line_idx += 1
    logger.debug(f"TILT: {tilt}")

    # Parse TILT data if INCLUDE
    tilt_data = None
    if tilt == 'INCLUDE':
        lamp_geometry_tilt = int(lines[line_idx].strip())
        line_idx += 1
        num_tilt_angles = int(lines[line_idx].strip())
        line_idx += 1
        tilt_angles = [float(x) for x in lines[line_idx].split()]
        line_idx += 1
        tilt_multipliers = [float(x) for x in lines[line_idx].split()]
        line_idx += 1

        tilt_data = {
            'lamp_geometry': lamp_geometry_tilt,
            'num_angles': num_tilt_angles,
            'angles': tilt_angles,
            'multipliers': tilt_multipliers
        }
        logger.debug(f"Parsed TILT data with {num_tilt_angles} angles")

    # Main parameters line
    params = []
    while len(params) < 10:
        params.extend([float(x) for x in lines[line_idx].split()])
        line_idx += 1

    num_lamps = int(params[0])
    lumens_per_lamp = float(params[1])
    candela_multiplier = float(params[2])
    num_vertical_angles = int(params[3])
    num_horizontal_angles = int(params[4])
    photometric_type = int(params[5])
    units_type = int(params[6])
    width = float(params[7])
    length = float(params[8])
    height = float(params[9])

    logger.debug(f"Grid: {num_vertical_angles}V × {num_horizontal_angles}H, Type: {photometric_type}")

    # Ballast/watts line
    ballast_params = []
    while len(ballast_params) < 3:
        ballast_params.extend([float(x) for x in lines[line_idx].split()])
        line_idx += 1

    ballast_factor = float(ballast_params[0])
    future_use = float(ballast_params[1])
    input_watts = float(ballast_params[2])

    # Vertical angles
    vertical_angles = []
    while len(vertical_angles) < num_vertical_angles:
        vertical_angles.extend([float(x) for x in lines[line_idx].split()])
        line_idx += 1
    vertical_angles = np.array(vertical_angles[:num_vertical_angles])

    # Horizontal angles
    horizontal_angles = []
    while len(horizontal_angles) < num_horizontal_angles:
        horizontal_angles.extend([float(x) for x in lines[line_idx].split()])
        line_idx += 1
    horizontal_angles = np.array(horizontal_angles[:num_horizontal_angles])

    # Candela values (2D grid: num_horizontal_angles × num_vertical_angles)
    candela_values = []
    for h_idx in range(num_horizontal_angles):
        row = []
        while len(row) < num_vertical_angles:
            row.extend([float(x) for x in lines[line_idx].split()])
            line_idx += 1
        candela_values.append(row[:num_vertical_angles])

    candela_values = np.array(candela_values)

    logger.info(f"Parsed IES file successfully: {candela_values.shape} candela grid")

    # Return structured data
    return {
        # Important photometric data (affects cache key)
        'version': version,
        'tilt': tilt,
        'tilt_data': tilt_data,
        'vertical_angles': vertical_angles,
        'horizontal_angles': horizontal_angles,
        'candela_values': candela_values,
        'num_lamps': num_lamps,
        'lumens_per_lamp': lumens_per_lamp,
        'candela_multiplier': candela_multiplier,
        'photometric_type': photometric_type,
        'units_type': units_type,
        'lamp_geometry': {
            'width': width,
            'length': length,
            'height': height
        },
        'ballast_factor': ballast_factor,
        'input_watts': input_watts,

        # Metadata (not used for cache key)
        'metadata': metadata,
        'filename': os.path.basename(ies_path),
        'file_modified_date': str(os.path.getmtime(ies_path)),
    }


# ==============================================================================
# Canonicalization
# ==============================================================================

def canonicalize_ies_struct(
    ies_struct: Dict[str, Any],
    precision: int = 6,
    normalize_units_to: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a canonical representation of IES data for stable hashing.

    This function:
    1. Extracts only the photometrically important fields
    2. Normalizes arrays to consistent dtype and precision
    3. Optionally converts units to a standard form
    4. Removes all metadata that doesn't affect the model output

    Args:
        ies_struct: Parsed IES data from parse_ies_to_struct()
        precision: Number of decimal places to round floats (default: 6)
        normalize_units_to: If set, convert units to this standard ('feet' or 'meters')

    Returns:
        Canonical dictionary containing only important, normalized data
    """
    logger.debug("Canonicalizing IES structure")

    # Extract important fields only
    canonical = {}

    # === Version (affects data interpretation) ===
    canonical['version'] = str(ies_struct['version'])

    # === TILT data (affects photometric output) ===
    canonical['tilt'] = str(ies_struct['tilt'])
    if ies_struct['tilt_data'] is not None:
        tilt_data = ies_struct['tilt_data']
        canonical['tilt_data'] = {
            'lamp_geometry': int(tilt_data['lamp_geometry']),
            'angles': [round(float(a), precision) for a in tilt_data['angles']],
            'multipliers': [round(float(m), precision) for m in tilt_data['multipliers']]
        }

    # === Angular data ===
    # Convert to numpy arrays and normalize to float64, then round
    vertical_angles = np.asarray(ies_struct['vertical_angles'], dtype=np.float64)
    horizontal_angles = np.asarray(ies_struct['horizontal_angles'], dtype=np.float64)

    canonical['vertical_angles'] = np.round(vertical_angles, decimals=precision).tolist()
    canonical['horizontal_angles'] = np.round(horizontal_angles, decimals=precision).tolist()

    # === Candela values (intensity distribution) ===
    candela_values = np.asarray(ies_struct['candela_values'], dtype=np.float64)
    canonical['candela_values'] = np.round(candela_values, decimals=precision).tolist()

    # === Lamp specifications ===
    canonical['num_lamps'] = int(ies_struct['num_lamps'])
    canonical['lumens_per_lamp'] = round(float(ies_struct['lumens_per_lamp']), precision)
    canonical['candela_multiplier'] = round(float(ies_struct['candela_multiplier']), precision)
    canonical['ballast_factor'] = round(float(ies_struct['ballast_factor']), precision)
    canonical['input_watts'] = round(float(ies_struct['input_watts']), precision)

    # === Photometric type ===
    canonical['photometric_type'] = int(ies_struct['photometric_type'])

    # === Units handling ===
    # units_type is an integer: 1=feet, 2=meters
    units_type_int = int(ies_struct['units_type'])
    units_type_str = 'feet' if units_type_int == 1 else 'meters'

    if normalize_units_to:
        # If normalizing units, convert geometry and store normalized unit
        normalize_units_to = normalize_units_to.lower()

        if units_type_str != normalize_units_to:
            logger.debug(f"Converting units from {units_type_str} to {normalize_units_to}")
            conversion_factor = 0.3048 if (units_type_str == 'feet' and normalize_units_to == 'meters') else (
                3.28084 if (units_type_str == 'meters' and normalize_units_to == 'feet') else 1.0
            )
        else:
            conversion_factor = 1.0

        canonical['units_type'] = normalize_units_to
    else:
        # Keep original units if not normalizing (store as string for consistency)
        canonical['units_type'] = units_type_str
        conversion_factor = 1.0

    # === Lamp geometry ===
    # Apply unit conversion if needed
    if 'lamp_geometry' in ies_struct and ies_struct['lamp_geometry']:
        geometry = {}
        for key, value in ies_struct['lamp_geometry'].items():
            converted_value = float(value) * conversion_factor
            geometry[key] = round(converted_value, precision)
        canonical['lamp_geometry'] = geometry
    else:
        canonical['lamp_geometry'] = {}

    # NOTE: We explicitly DO NOT include:
    # - metadata (all [KEYWORD] fields)
    # - filename, file_modified_date
    # - any other purely descriptive information

    logger.debug(f"Canonical structure created with {len(canonical)} important fields")
    return canonical


# ==============================================================================
# Stable Hashing
# ==============================================================================

def hash_canonical_ies(canonical: Dict[str, Any]) -> str:
    """
    Compute a stable SHA-256 hash from canonical IES data.

    The hash is computed from a JSON serialization with:
    - Sorted keys (ensures field order doesn't matter)
    - Compact separators (no whitespace variations)
    - UTF-8 encoding

    This ensures that two IES files with identical photometric content
    will always produce the same hash, regardless of:
    - Field order in the dictionary
    - Metadata differences
    - File path or timestamp

    Args:
        canonical: Canonical IES dictionary from canonicalize_ies_struct()

    Returns:
        64-character hexadecimal SHA-256 hash string
    """
    # Serialize to JSON with stable formatting
    # - sort_keys=True: ensures consistent field ordering
    # - separators: removes whitespace for compact, consistent output
    json_str = json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True  # Use ASCII encoding for maximum stability
    )

    # Compute SHA-256 hash
    hash_obj = hashlib.sha256(json_str.encode('utf-8'))
    hash_hex = hash_obj.hexdigest()

    logger.debug(f"Computed hash: {hash_hex[:16]}... (length: {len(hash_hex)})")
    return hash_hex


def compute_ies_content_hash(
    ies_path: str,
    precision: int = 6,
    normalize_units_to: Optional[str] = None
) -> str:
    """
    Convenience function: parse IES, canonicalize, and hash in one step.

    Args:
        ies_path: Path to IES file
        precision: Decimal precision for rounding (default: 6)
        normalize_units_to: Optional unit normalization ('feet' or 'meters')

    Returns:
        SHA-256 hash of the canonical IES content
    """
    ies_struct = parse_ies_to_struct(ies_path)
    canonical = canonicalize_ies_struct(ies_struct, precision, normalize_units_to)
    return hash_canonical_ies(canonical)


# ==============================================================================
# Cache Management
# ==============================================================================

def get_or_create_pth_from_ies(
    ies_path: str,
    cache_dir: str,
    model_builder_fn: Callable[[Dict[str, Any], str], Any],
    device: str = "cpu",
    precision: int = 6,
    normalize_units_to: Optional[str] = None,
    force_recompute: bool = False
) -> str:
    """
    Get cached .pth file or create it by processing the IES file.

    This is the main entry point for the caching system. It:
    1. Parses the IES file
    2. Computes a content-based hash
    3. Checks if a .pth file exists for that hash
    4. Returns cached path (hit) or computes and caches (miss)

    Args:
        ies_path: Path to the IES photometric file
        cache_dir: Directory to store cached .pth files
        model_builder_fn: Function that processes IES data and returns a model/tensor
                         Signature: fn(ies_struct: dict, device: str) -> Any (model or state_dict)
        device: PyTorch device ('cpu', 'cuda', etc.)
        precision: Decimal precision for canonical representation (default: 6)
        normalize_units_to: Optional unit normalization for consistent caching
        force_recompute: If True, skip cache and recompute (default: False)

    Returns:
        Path to the .pth file (either cached or newly created)

    Example:
        >>> def my_model_builder(ies_struct, device):
        ...     # Process IES data into a model
        ...     model = create_model_from_ies(ies_struct)
        ...     return model.state_dict()
        >>>
        >>> pth_path = get_or_create_pth_from_ies(
        ...     "data/light_001.ies",
        ...     "cache/",
        ...     my_model_builder,
        ...     device="cuda"
        ... )
    """
    # Ensure cache directory exists
    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)

    # Step 1: Parse IES file
    logger.info(f"Processing IES file: {ies_path}")
    ies_struct = parse_ies_to_struct(ies_path)

    # Step 2: Create canonical representation and compute hash
    canonical = canonicalize_ies_struct(ies_struct, precision, normalize_units_to)
    content_hash = hash_canonical_ies(canonical)

    # Step 3: Define cache file path
    cached_pth_path = cache_path / f"{content_hash}.pth"

    # Step 4: Check cache
    if not force_recompute and cached_pth_path.exists():
        logger.info(f"✓ CACHE HIT: {content_hash[:16]}...")
        logger.info(f"  Using cached file: {cached_pth_path}")
        return str(cached_pth_path)

    # Step 5: Cache miss - compute and save
    logger.info(f"✗ CACHE MISS: {content_hash[:16]}...")
    logger.info(f"  Running expensive AI pipeline...")

    # Run the expensive model building function
    result = model_builder_fn(ies_struct, device)

    # Save to cache
    logger.info(f"  Saving to cache: {cached_pth_path}")
    torch.save(result, cached_pth_path)

    logger.info(f"  Done! Cache key: {content_hash}")
    return str(cached_pth_path)


def clear_cache(cache_dir: str, confirm: bool = True) -> int:
    """
    Clear all .pth files from the cache directory.

    Args:
        cache_dir: Cache directory path
        confirm: If True, require confirmation before deletion (default: True)

    Returns:
        Number of files deleted
    """
    cache_path = Path(cache_dir)

    if not cache_path.exists():
        logger.warning(f"Cache directory does not exist: {cache_dir}")
        return 0

    pth_files = list(cache_path.glob("*.pth"))

    if not pth_files:
        logger.info("Cache is already empty")
        return 0

    if confirm:
        logger.warning(f"About to delete {len(pth_files)} cached .pth files")
        response = input("Continue? (y/n): ")
        if response.lower() != 'y':
            logger.info("Cache clearing cancelled")
            return 0

    count = 0
    for pth_file in pth_files:
        pth_file.unlink()
        count += 1

    logger.info(f"Deleted {count} cached files")
    return count


def get_cache_stats(cache_dir: str) -> Dict[str, Any]:
    """
    Get statistics about the cache directory.

    Args:
        cache_dir: Cache directory path

    Returns:
        Dictionary with cache statistics (num_files, total_size_mb, etc.)
    """
    cache_path = Path(cache_dir)

    if not cache_path.exists():
        return {
            'num_files': 0,
            'total_size_bytes': 0,
            'total_size_mb': 0.0,
            'exists': False
        }

    pth_files = list(cache_path.glob("*.pth"))
    total_bytes = sum(f.stat().st_size for f in pth_files)

    return {
        'num_files': len(pth_files),
        'total_size_bytes': total_bytes,
        'total_size_mb': total_bytes / (1024 * 1024),
        'exists': True
    }


# ==============================================================================
# Example Usage
# ==============================================================================

if __name__ == "__main__":
    """
    Example demonstrating cache behavior with a dummy model builder.
    """

    print("=" * 80)
    print("IES Content-Based Caching System - Example Usage")
    print("=" * 80)
    print()

    # === Define a dummy model builder function ===
    def dummy_model_builder(ies_struct: Dict[str, Any], device: str) -> Dict[str, Any]:
        """
        Example model builder that simulates expensive AI processing.

        In reality, this would:
        1. Convert IES photometric data to tensors
        2. Run through a neural network
        3. Return the trained/processed model state
        """
        import time

        print(f"    [Model Builder] Processing IES data on {device}...")
        print(f"    [Model Builder] Photometric type: {ies_struct['photometric_type']}")
        print(f"    [Model Builder] Grid size: {len(ies_struct['vertical_angles'])} × {len(ies_struct['horizontal_angles'])}")

        # Simulate expensive computation
        time.sleep(2)

        # Create a dummy model state (in reality, this would be your trained model)
        candela_tensor = torch.tensor(ies_struct['candela_values'], dtype=torch.float32)

        model_state = {
            'candela_embedding': candela_tensor,
            'metadata': {
                'num_lamps': ies_struct['num_lamps'],
                'lumens': ies_struct['lumens_per_lamp']
            }
        }

        print(f"    [Model Builder] Processing complete!")
        return model_state

    # === Setup ===
    cache_directory = "ies_cache"
    example_ies_path = "example_light.ies"

    # Create a dummy IES file for testing (since we're using the stub parser)
    Path(example_ies_path).touch()

    print(f"Cache directory: {cache_directory}")
    print(f"Example IES file: {example_ies_path}")
    print()

    # === First call - Cache miss ===
    print("\n" + "-" * 80)
    print("FIRST CALL (Cache Miss - will compute)")
    print("-" * 80)

    pth_path_1 = get_or_create_pth_from_ies(
        ies_path=example_ies_path,
        cache_dir=cache_directory,
        model_builder_fn=dummy_model_builder,
        device="cpu",
        precision=6,
        normalize_units_to="meters"  # Normalize to meters for consistency
    )

    print(f"\nResult: {pth_path_1}")

    # === Second call - Cache hit ===
    print("\n" + "-" * 80)
    print("SECOND CALL (Cache Hit - will reuse)")
    print("-" * 80)

    pth_path_2 = get_or_create_pth_from_ies(
        ies_path=example_ies_path,
        cache_dir=cache_directory,
        model_builder_fn=dummy_model_builder,
        device="cpu",
        precision=6,
        normalize_units_to="meters"
    )

    print(f"\nResult: {pth_path_2}")

    # Verify same path
    assert pth_path_1 == pth_path_2, "Cache should return same path!"
    print(f"\n✓ Confirmed: Both calls returned the same cached file")

    # === Cache statistics ===
    print("\n" + "-" * 80)
    print("CACHE STATISTICS")
    print("-" * 80)

    stats = get_cache_stats(cache_directory)
    print(f"Number of cached files: {stats['num_files']}")
    print(f"Total cache size: {stats['total_size_mb']:.2f} MB")

    # === Demonstrate that content hash is stable ===
    print("\n" + "-" * 80)
    print("CONTENT HASH STABILITY TEST")
    print("-" * 80)

    # Create another "different" IES file with same content (different name)
    different_filename = "completely_different_name.ies"
    Path(different_filename).touch()

    print(f"Testing with different filename: {different_filename}")
    print("(But same content since we're using stub parser)")

    pth_path_3 = get_or_create_pth_from_ies(
        ies_path=different_filename,
        cache_dir=cache_directory,
        model_builder_fn=dummy_model_builder,
        device="cpu",
        precision=6,
        normalize_units_to="meters"
    )

    print(f"\nResult: {pth_path_3}")

    assert pth_path_3 == pth_path_1, "Different filenames with same content should use same cache!"
    print(f"\n✓ Confirmed: Content-based caching works! Filename doesn't affect cache key.")

    # === Example: Computing content hash directly ===
    print("\n" + "-" * 80)
    print("DIRECT HASH COMPUTATION")
    print("-" * 80)

    hash_value = compute_ies_content_hash(
        example_ies_path,
        precision=6,
        normalize_units_to="meters"
    )

    print(f"Content hash for '{example_ies_path}':")
    print(f"  {hash_value}")
    print(f"\nExpected cache file: {cache_directory}/{hash_value}.pth")

    # === Cleanup example files ===
    print("\n" + "-" * 80)
    print("CLEANUP")
    print("-" * 80)

    Path(example_ies_path).unlink(missing_ok=True)
    Path(different_filename).unlink(missing_ok=True)

    print("Example IES files removed")
    print(f"Cache directory '{cache_directory}' retained with {stats['num_files']} file(s)")
    print("\nExample complete!")
