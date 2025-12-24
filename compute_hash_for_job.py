"""
Compute hash for the downloaded job IES file and add it to DynamoDB.
"""

from ies_cache import compute_ies_content_hash
from ies_dynamodb_test import add_hash_to_item

# File and DynamoDB path
ies_file = r"C:\Users\aisaa\Projects\Hash\test_job.ies"
ies_path = "s3://photometrics-ai-app-files/training/low-priority-ies/GCJ3-30J-MV-30K-3R-XX-090 S.ies"

print("=" * 80)
print("Add Hash to Completed Job")
print("=" * 80)

# Compute hash
print(f"\nComputing hash for: {ies_file}")
content_hash = compute_ies_content_hash(ies_file, normalize_units_to="meters")
print(f"Hash: {content_hash}")

# Add to DynamoDB
print(f"\nAdding hash to DynamoDB item:")
print(f"  IES Path: {ies_path}")
success = add_hash_to_item(ies_path, content_hash)

if success:
    print("\n" + "=" * 80)
    print("[SUCCESS] Hash added to DynamoDB!")
    print("=" * 80)
    print(f"\nNow when we check this hash, it should be found.")
    print(f"Hash: {content_hash}")
else:
    print("\n[ERROR] Failed to add hash")
