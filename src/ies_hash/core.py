"""
IES Content Hashing - Single Source of Truth

Content-based hashing for IES photometric files.
Computes SHA-256 hash of canonical IES data, ignoring all metadata.

This ensures that IES files with identical photometric data produce
identical hashes, regardless of:
- Filename or file path
- Metadata (manufacturer, test date, comments, [PROCESSED] timestamp)
- Whitespace or formatting differences
- Field ordering

This module is the authoritative source for IES hashing across
all Photometrics AI services.
"""

import hashlib
import json
import logging
import os
from typing import Dict, Any, Optional

import numpy as np


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ==============================================================================
# IES Parsing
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
    logger.debug(f"Parsing IES file: {ies_path}")

    with open(ies_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    # Parse line by line
    line_idx = 0

    # Line 1: Version
    version = lines[line_idx].strip()
    line_idx += 1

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

    # TILT line
    tilt_line = lines[line_idx].strip()
    tilt = tilt_line.replace('TILT=', '')
    line_idx += 1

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

    # Ballast/watts line
    ballast_params = []
    while len(ballast_params) < 3:
        ballast_params.extend([float(x) for x in lines[line_idx].split()])
        line_idx += 1

    ballast_factor = float(ballast_params[0])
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

    # Candela values (2D grid: num_horizontal_angles x num_vertical_angles)
    candela_values = []
    for h_idx in range(num_horizontal_angles):
        row = []
        while len(row) < num_vertical_angles:
            row.extend([float(x) for x in lines[line_idx].split()])
            line_idx += 1
        candela_values.append(row[:num_vertical_angles])

    candela_values = np.array(candela_values)

    logger.debug(f"Parsed IES file: {candela_values.shape} candela grid")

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
    units_type_int = int(ies_struct['units_type'])
    units_type_str = 'feet' if units_type_int == 1 else 'meters'

    if normalize_units_to:
        normalize_units_to = normalize_units_to.lower()

        if units_type_str != normalize_units_to:
            conversion_factor = 0.3048 if (units_type_str == 'feet' and normalize_units_to == 'meters') else (
                3.28084 if (units_type_str == 'meters' and normalize_units_to == 'feet') else 1.0
            )
        else:
            conversion_factor = 1.0

        canonical['units_type'] = normalize_units_to
    else:
        canonical['units_type'] = units_type_str
        conversion_factor = 1.0

    # === Lamp geometry ===
    if 'lamp_geometry' in ies_struct and ies_struct['lamp_geometry']:
        geometry = {}
        for key, value in ies_struct['lamp_geometry'].items():
            converted_value = float(value) * conversion_factor
            geometry[key] = round(converted_value, precision)
        canonical['lamp_geometry'] = geometry
    else:
        canonical['lamp_geometry'] = {}

    # NOTE: We explicitly DO NOT include:
    # - metadata (all [KEYWORD] fields including [PROCESSED])
    # - filename, file_modified_date
    # - any other purely descriptive information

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
    json_str = json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True
    )

    hash_obj = hashlib.sha256(json_str.encode('utf-8'))
    return hash_obj.hexdigest()


def compute_ies_content_hash(
    ies_path: str,
    precision: int = 6,
    normalize_units_to: Optional[str] = None
) -> str:
    """
    Convenience function: parse IES, canonicalize, and hash in one step.

    This is the main entry point for computing IES content hashes.

    Args:
        ies_path: Path to IES file
        precision: Decimal precision for rounding (default: 6)
        normalize_units_to: Optional unit normalization ('feet' or 'meters')

    Returns:
        64-character hexadecimal SHA-256 hash of the canonical IES content

    Example:
        >>> hash1 = compute_ies_content_hash("fixture_a.ies")
        >>> hash2 = compute_ies_content_hash("fixture_a_renamed.ies")
        >>> assert hash1 == hash2  # Same content = same hash
    """
    ies_struct = parse_ies_to_struct(ies_path)
    canonical = canonicalize_ies_struct(ies_struct, precision, normalize_units_to)
    return hash_canonical_ies(canonical)
