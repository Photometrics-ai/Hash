"""
Test that we can detect an existing hash and skip training.
"""

from ies_cache import compute_ies_content_hash
from ies_dynamodb_test import check_hash_exists

# The file we just added to DynamoDB
ies_file = r"C:\Users\aisaa\Projects\Hash\test_job.ies"

print("=" * 80)
print("Test: SKIP TRAINING Workflow")
print("=" * 80)

# Compute hash
print(f"\nStep 1: Computing hash for IES file...")
content_hash = compute_ies_content_hash(ies_file, normalize_units_to="meters")
print(f"Hash: {content_hash}")

# Check if it exists in DynamoDB
print(f"\nStep 2: Checking if hash exists in completed jobs...")
result = check_hash_exists(content_hash)

# Workflow decision
print("\n" + "=" * 80)
print("WORKFLOW DECISION")
print("=" * 80)

if result['exists']:
    print("\n[SKIP TRAINING] Hash found in completed jobs!")
    print("\nExisting job(s):")
    for item in result['items']:
        ies_path = item.get('ies_path', {}).get('S', 'unknown')
        print(f"  - {ies_path}")
    print("\nAction: Use existing model, skip training")
else:
    print("\n[TRAIN] Hash not found in completed jobs")
    print("Action: Proceed with training")

print("\n" + "=" * 80)
print("TEST COMPLETE")
print("=" * 80)
