"""
Test that filename and file metadata don't affect the cache hash.
"""

import shutil
import time
from pathlib import Path
from ies_cache import compute_ies_content_hash

# Original IES file
original_file = r"c:\Users\aisaa\Downloads\LeotekIESFiles\GCJ G_3000K WW\IES GCJ2-20G-MV-WW-3-XX-1A 060515.ies"

# Create copies with different names
test_dir = Path("test_filename_test")
test_dir.mkdir(exist_ok=True)

copy1 = test_dir / "light_fixture_v1.ies"
copy2 = test_dir / "COMPLETELY_DIFFERENT_NAME_12345.ies"
copy3 = test_dir / "x.ies"

print("=" * 80)
print("Testing: Filename Independence")
print("=" * 80)
print()

try:
    # Create copies
    print("Creating copies with different filenames...")
    shutil.copy(original_file, copy1)
    time.sleep(0.1)  # Ensure different timestamps
    shutil.copy(original_file, copy2)
    time.sleep(0.1)
    shutil.copy(original_file, copy3)
    print(f"  Original: {Path(original_file).name}")
    print(f"  Copy 1:   {copy1.name}")
    print(f"  Copy 2:   {copy2.name}")
    print(f"  Copy 3:   {copy3.name}")
    print()

    # Get file timestamps (to show they're different)
    print("File timestamps:")
    print(f"  Copy 1: {copy1.stat().st_mtime}")
    print(f"  Copy 2: {copy2.stat().st_mtime}")
    print(f"  Copy 3: {copy3.stat().st_mtime}")
    print()

    # Compute hashes
    print("Computing content hashes...")
    hash_original = compute_ies_content_hash(original_file)
    hash_copy1 = compute_ies_content_hash(str(copy1))
    hash_copy2 = compute_ies_content_hash(str(copy2))
    hash_copy3 = compute_ies_content_hash(str(copy3))

    print(f"  Original:  {hash_original}")
    print(f"  Copy 1:    {hash_copy1}")
    print(f"  Copy 2:    {hash_copy2}")
    print(f"  Copy 3:    {hash_copy3}")
    print()

    # Verify all hashes are identical
    if hash_original == hash_copy1 == hash_copy2 == hash_copy3:
        print("=" * 80)
        print("[SUCCESS] All hashes are IDENTICAL!")
        print("=" * 80)
        print()
        print("This proves that:")
        print("  - Filename does NOT affect the cache key")
        print("  - File timestamp does NOT affect the cache key")
        print("  - File path does NOT affect the cache key")
        print()
        print("Only the photometric content inside the file matters.")
    else:
        print("[FAILURE] Hashes differ!")
        if hash_original != hash_copy1:
            print(f"  Original != Copy 1")
        if hash_original != hash_copy2:
            print(f"  Original != Copy 2")
        if hash_original != hash_copy3:
            print(f"  Original != Copy 3")

finally:
    # Cleanup
    print()
    print("Cleaning up test files...")
    if test_dir.exists():
        shutil.rmtree(test_dir)
    print("Done!")
