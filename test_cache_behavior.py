"""
Test the full caching behavior with the real IES parser.
"""

import logging
import time
from ies_cache import get_or_create_pth_from_ies, get_cache_stats, clear_cache
import torch

# Enable info logging
logging.basicConfig(level=logging.INFO)

# Test with the real IES file
ies_file = r"c:\Users\aisaa\Downloads\LeotekIESFiles\GCJ G_3000K WW\IES GCJ2-20G-MV-WW-3-XX-1A 060515.ies"
cache_dir = "test_ies_cache"

# Dummy model builder for testing
def dummy_model_builder(ies_struct, device):
    """Simulates an expensive AI pipeline."""
    print(f"    [Model Builder] Processing photometric data...")
    print(f"    [Model Builder] Grid size: {ies_struct['candela_values'].shape}")

    # Simulate expensive computation
    time.sleep(1)

    # Create a dummy model (in reality, this would be your trained model)
    candela_tensor = torch.tensor(ies_struct['candela_values'], dtype=torch.float32)

    model_state = {
        'candela_embedding': candela_tensor,
        'metadata': {
            'num_lamps': ies_struct['num_lamps'],
            'input_watts': ies_struct['input_watts']
        }
    }

    print(f"    [Model Builder] Processing complete!")
    return model_state

print("=" * 80)
print("IES Cache Behavior Test")
print("=" * 80)
print()

# Clear any existing cache
print("Clearing cache...")
clear_cache(cache_dir, confirm=False)
print()

# FIRST CALL - Should be a cache miss
print("-" * 80)
print("TEST 1: First call (expecting CACHE MISS)")
print("-" * 80)
start1 = time.time()
pth_path_1 = get_or_create_pth_from_ies(
    ies_path=ies_file,
    cache_dir=cache_dir,
    model_builder_fn=dummy_model_builder,
    device="cpu",
    normalize_units_to="meters"
)
time1 = time.time() - start1
print(f"Time: {time1:.2f}s")
print(f"Path: {pth_path_1}")
print()

# SECOND CALL - Should be a cache hit
print("-" * 80)
print("TEST 2: Second call (expecting CACHE HIT)")
print("-" * 80)
start2 = time.time()
pth_path_2 = get_or_create_pth_from_ies(
    ies_path=ies_file,
    cache_dir=cache_dir,
    model_builder_fn=dummy_model_builder,
    device="cpu",
    normalize_units_to="meters"
)
time2 = time.time() - start2
print(f"Time: {time2:.2f}s")
print(f"Path: {pth_path_2}")
print()

# Verify paths are the same
if pth_path_1 == pth_path_2:
    print("[OK] Both calls returned the same cached file!")
else:
    print("[ERROR] Different paths returned!")

# Verify cache hit was faster
if time2 < time1:
    print(f"[OK] Cache hit was {time1/time2:.1f}x faster than cache miss")
else:
    print("[WARNING] Cache hit was not faster (unexpected)")

print()

# Cache stats
print("-" * 80)
print("CACHE STATISTICS")
print("-" * 80)
stats = get_cache_stats(cache_dir)
print(f"Number of cached files: {stats['num_files']}")
print(f"Total cache size: {stats['total_size_mb']:.2f} MB")

print()
print("=" * 80)
print("CACHE BEHAVIOR TEST COMPLETE!")
print("=" * 80)
