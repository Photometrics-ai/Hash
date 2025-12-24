"""
Test the IES parser with a real IES file.
"""

import logging
from ies_cache import parse_ies_to_struct, canonicalize_ies_struct, hash_canonical_ies

# Enable debug logging
logging.basicConfig(level=logging.DEBUG)

# Test with the real IES file
ies_file = r"c:\Users\aisaa\Downloads\LeotekIESFiles\GCJ G_3000K WW\IES GCJ2-20G-MV-WW-3-XX-1A 060515.ies"

print("=" * 80)
print("Testing IES Parser with Real File")
print("=" * 80)
print()

try:
    # Parse the file
    print("Parsing IES file...")
    ies_data = parse_ies_to_struct(ies_file)

    print("\n[OK] Parse successful!")
    print(f"  Version: {ies_data['version']}")
    print(f"  TILT: {ies_data['tilt']}")
    print(f"  Grid: {len(ies_data['vertical_angles'])}V × {len(ies_data['horizontal_angles'])}H")
    print(f"  Candela values shape: {ies_data['candela_values'].shape}")
    print(f"  Num lamps: {ies_data['num_lamps']}")
    print(f"  Lumens per lamp: {ies_data['lumens_per_lamp']}")
    print(f"  Photometric type: {ies_data['photometric_type']}")
    print(f"  Units: {ies_data['units_type']} (1=feet, 2=meters)")
    print(f"  Geometry: {ies_data['lamp_geometry']}")
    print(f"  Metadata fields: {list(ies_data['metadata'].keys())}")

    # Canonicalize
    print("\nCanonicalizing...")
    canonical = canonicalize_ies_struct(ies_data, precision=6, normalize_units_to=None)

    print("[OK] Canonicalization successful!")
    print(f"  Canonical fields: {list(canonical.keys())}")

    # Compute hash
    print("\nComputing hash...")
    content_hash = hash_canonical_ies(canonical)

    print("[OK] Hash computed successfully!")
    print(f"  Content hash: {content_hash}")
    print(f"  Hash length: {len(content_hash)} characters")

    print("\n" + "=" * 80)
    print("SUCCESS: All operations completed!")
    print("=" * 80)

except Exception as e:
    print(f"\n[ERROR]: {e}")
    import traceback
    traceback.print_exc()
