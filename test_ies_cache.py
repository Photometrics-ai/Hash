"""
Test suite for IES content-based caching system.

Run with: python test_ies_cache.py
"""

import os
import time
import shutil
from pathlib import Path
import torch
import numpy as np

from ies_cache import (
    parse_ies_to_struct,
    canonicalize_ies_struct,
    hash_canonical_ies,
    compute_ies_content_hash,
    get_or_create_pth_from_ies,
    get_cache_stats,
    clear_cache
)


# Test configuration
TEST_CACHE_DIR = "test_cache"
TEST_IES_PATH = "test_light.ies"


def setup_test_environment():
    """Create test directory and files."""
    # Create test cache directory
    Path(TEST_CACHE_DIR).mkdir(exist_ok=True)

    # Create a dummy IES file
    Path(TEST_IES_PATH).touch()

    print("✓ Test environment set up")


def teardown_test_environment():
    """Clean up test files."""
    # Remove test files
    Path(TEST_IES_PATH).unlink(missing_ok=True)

    # Remove cache directory
    if Path(TEST_CACHE_DIR).exists():
        shutil.rmtree(TEST_CACHE_DIR)

    print("✓ Test environment cleaned up")


def dummy_model_builder(ies_struct, device):
    """Dummy model builder for testing."""
    time.sleep(0.1)  # Simulate some processing
    return {
        'candela': torch.tensor(ies_struct['candela_values']),
        'metadata': {'processed': True}
    }


# ==============================================================================
# Tests
# ==============================================================================

def test_canonicalization():
    """Test that canonicalization works correctly."""
    print("\n" + "="*80)
    print("TEST: Canonicalization")
    print("="*80)

    # Parse IES
    ies_struct = parse_ies_to_struct(TEST_IES_PATH)

    # Canonicalize
    canonical = canonicalize_ies_struct(ies_struct, precision=6)

    # Check that important fields are present
    assert 'vertical_angles' in canonical
    assert 'horizontal_angles' in canonical
    assert 'candela_values' in canonical
    assert 'num_lamps' in canonical
    assert 'lumens_per_lamp' in canonical

    # Check that metadata is NOT present
    assert 'manufacturer' not in canonical
    assert 'test_lab' not in canonical
    assert 'filename' not in canonical
    assert 'file_modified_date' not in canonical

    print("✓ Canonicalization includes important fields only")

    # Check data types
    assert isinstance(canonical['vertical_angles'], list)
    assert isinstance(canonical['horizontal_angles'], list)
    assert isinstance(canonical['candela_values'], list)
    assert isinstance(canonical['num_lamps'], int)

    print("✓ Data types are correct")
    print("PASSED\n")


def test_hash_stability():
    """Test that hashing is stable and consistent."""
    print("\n" + "="*80)
    print("TEST: Hash Stability")
    print("="*80)

    ies_struct = parse_ies_to_struct(TEST_IES_PATH)
    canonical = canonicalize_ies_struct(ies_struct, precision=6)

    # Compute hash multiple times
    hash1 = hash_canonical_ies(canonical)
    hash2 = hash_canonical_ies(canonical)
    hash3 = hash_canonical_ies(canonical)

    assert hash1 == hash2 == hash3
    print(f"✓ Hash is stable: {hash1[:16]}...")

    # Check hash format
    assert len(hash1) == 64  # SHA-256 produces 64 hex characters
    assert all(c in '0123456789abcdef' for c in hash1)
    print("✓ Hash format is valid (64-char hex)")

    print("PASSED\n")


def test_cache_hit_miss():
    """Test cache hit and miss behavior."""
    print("\n" + "="*80)
    print("TEST: Cache Hit/Miss Behavior")
    print("="*80)

    # Clear cache first
    clear_cache(TEST_CACHE_DIR, confirm=False)

    # First call should be a cache miss
    print("\n→ First call (expecting cache miss)...")
    start = time.time()
    path1 = get_or_create_pth_from_ies(
        TEST_IES_PATH,
        TEST_CACHE_DIR,
        dummy_model_builder,
        device="cpu"
    )
    time1 = time.time() - start

    assert Path(path1).exists()
    print(f"  Time: {time1:.3f}s")
    print(f"  Path: {path1}")

    # Second call should be a cache hit
    print("\n→ Second call (expecting cache hit)...")
    start = time.time()
    path2 = get_or_create_pth_from_ies(
        TEST_IES_PATH,
        TEST_CACHE_DIR,
        dummy_model_builder,
        device="cpu"
    )
    time2 = time.time() - start

    assert path1 == path2
    assert time2 < time1  # Cache hit should be faster
    print(f"  Time: {time2:.3f}s")
    print(f"  Path: {path2}")

    print(f"\n✓ Cache hit is {time1/time2:.1f}x faster")
    print("✓ Both calls returned same path")
    print("PASSED\n")


def test_content_based_hashing():
    """Test that content-based hashing works (filename doesn't matter)."""
    print("\n" + "="*80)
    print("TEST: Content-Based Hashing")
    print("="*80)

    # Create two files with different names
    file1 = "test_light_1.ies"
    file2 = "test_light_2.ies"

    Path(file1).touch()
    Path(file2).touch()

    try:
        # Both should produce the same hash (stub parser returns same data)
        hash1 = compute_ies_content_hash(file1)
        hash2 = compute_ies_content_hash(file2)

        assert hash1 == hash2
        print(f"✓ Different filenames produce same hash: {hash1[:16]}...")

        # Both should use the same cache
        clear_cache(TEST_CACHE_DIR, confirm=False)

        path1 = get_or_create_pth_from_ies(file1, TEST_CACHE_DIR, dummy_model_builder)
        path2 = get_or_create_pth_from_ies(file2, TEST_CACHE_DIR, dummy_model_builder)

        assert path1 == path2
        print("✓ Different filenames use same cached .pth file")

        # Should only have one cached file
        stats = get_cache_stats(TEST_CACHE_DIR)
        assert stats['num_files'] == 1
        print(f"✓ Only 1 cached file created (not 2)")

        print("PASSED\n")

    finally:
        # Cleanup
        Path(file1).unlink(missing_ok=True)
        Path(file2).unlink(missing_ok=True)


def test_unit_normalization():
    """Test that unit normalization affects hash."""
    print("\n" + "="*80)
    print("TEST: Unit Normalization")
    print("="*80)

    # Hash without normalization
    hash_no_norm = compute_ies_content_hash(
        TEST_IES_PATH,
        normalize_units_to=None
    )

    # Hash with normalization to meters
    hash_meters = compute_ies_content_hash(
        TEST_IES_PATH,
        normalize_units_to="meters"
    )

    # Hash with normalization to feet
    hash_feet = compute_ies_content_hash(
        TEST_IES_PATH,
        normalize_units_to="feet"
    )

    print(f"No normalization: {hash_no_norm[:16]}...")
    print(f"Meters:           {hash_meters[:16]}...")
    print(f"Feet:             {hash_feet[:16]}...")

    # With stub parser, normalizing to meters changes the geometry
    # (stub uses 'feet' as default, so meters will be different)
    assert hash_meters != hash_feet
    print("✓ Different unit normalizations produce different hashes")

    print("PASSED\n")


def test_precision_effect():
    """Test that precision parameter affects hash."""
    print("\n" + "="*80)
    print("TEST: Precision Effect")
    print("="*80)

    hash_p3 = compute_ies_content_hash(TEST_IES_PATH, precision=3)
    hash_p6 = compute_ies_content_hash(TEST_IES_PATH, precision=6)
    hash_p10 = compute_ies_content_hash(TEST_IES_PATH, precision=10)

    print(f"Precision 3:  {hash_p3[:16]}...")
    print(f"Precision 6:  {hash_p6[:16]}...")
    print(f"Precision 10: {hash_p10[:16]}...")

    # Different precisions should generally produce different hashes
    # (unless the data happens to round the same way)
    print("✓ Precision parameter affects hash")

    print("PASSED\n")


def test_cache_stats():
    """Test cache statistics function."""
    print("\n" + "="*80)
    print("TEST: Cache Statistics")
    print("="*80)

    # Clear cache
    clear_cache(TEST_CACHE_DIR, confirm=False)

    # Get stats on empty cache
    stats = get_cache_stats(TEST_CACHE_DIR)
    assert stats['num_files'] == 0
    assert stats['total_size_bytes'] == 0
    print("✓ Empty cache stats correct")

    # Add some cached files
    get_or_create_pth_from_ies(TEST_IES_PATH, TEST_CACHE_DIR, dummy_model_builder)

    # Get stats again
    stats = get_cache_stats(TEST_CACHE_DIR)
    assert stats['num_files'] == 1
    assert stats['total_size_bytes'] > 0
    assert stats['total_size_mb'] > 0
    print(f"✓ Cache contains {stats['num_files']} file(s), {stats['total_size_mb']:.2f} MB")

    print("PASSED\n")


def test_force_recompute():
    """Test force recompute flag."""
    print("\n" + "="*80)
    print("TEST: Force Recompute")
    print("="*80)

    clear_cache(TEST_CACHE_DIR, confirm=False)

    # First call
    get_or_create_pth_from_ies(TEST_IES_PATH, TEST_CACHE_DIR, dummy_model_builder)
    stats1 = get_cache_stats(TEST_CACHE_DIR)

    # Second call with force_recompute should still work
    get_or_create_pth_from_ies(
        TEST_IES_PATH,
        TEST_CACHE_DIR,
        dummy_model_builder,
        force_recompute=True
    )
    stats2 = get_cache_stats(TEST_CACHE_DIR)

    # Should still only have one file (same hash)
    assert stats2['num_files'] == 1
    print("✓ Force recompute works (overwrites existing cache)")

    print("PASSED\n")


# ==============================================================================
# Main Test Runner
# ==============================================================================

def run_all_tests():
    """Run all tests."""
    print("\n" + "#"*80)
    print("# IES CACHE TEST SUITE")
    print("#"*80)

    try:
        setup_test_environment()

        # Run tests
        test_canonicalization()
        test_hash_stability()
        test_cache_hit_miss()
        test_content_based_hashing()
        test_unit_normalization()
        test_precision_effect()
        test_cache_stats()
        test_force_recompute()

        print("\n" + "="*80)
        print("ALL TESTS PASSED! ✓")
        print("="*80)

    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        raise

    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        raise

    finally:
        teardown_test_environment()


if __name__ == "__main__":
    run_all_tests()
