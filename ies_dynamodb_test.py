"""
Simple DynamoDB utility for testing IES content hash integration.

Tests the concept of checking/adding content hashes to the ies-training-jobs table.
"""

import boto3
from decimal import Decimal
from ies_cache import compute_ies_content_hash

# DynamoDB setup
dynamodb = boto3.client('dynamodb', region_name='us-east-2')
TABLE_NAME = 'ies-training-jobs'


def check_hash_exists(content_hash: str) -> dict:
    """
    Check if a content hash exists in completed training jobs.

    Uses scan with filter (simple approach for testing).
    Later can be optimized with GSI.

    Args:
        content_hash: SHA-256 hash of IES photometric content

    Returns:
        dict with 'exists' (bool) and 'items' (list of matching jobs)
    """
    print(f"\n[DynamoDB] Checking if hash exists: {content_hash[:16]}...")

    try:
        response = dynamodb.scan(
            TableName=TABLE_NAME,
            FilterExpression='content_hash = :hash AND #status = :status',
            ExpressionAttributeNames={
                '#status': 'status'  # 'status' is a reserved word
            },
            ExpressionAttributeValues={
                ':hash': {'S': content_hash},
                ':status': {'S': 'completed'}
            }
        )

        items = response.get('Items', [])
        exists = len(items) > 0

        if exists:
            print(f"[DynamoDB] [FOUND] HASH EXISTS - Found {len(items)} completed job(s)")
            for item in items:
                ies_path = item.get('ies_path', {}).get('S', 'unknown')
                print(f"           - {ies_path}")
        else:
            print(f"[DynamoDB] [NOT FOUND] HASH NOT FOUND - No completed jobs with this hash")

        return {
            'exists': exists,
            'items': items
        }

    except Exception as e:
        print(f"[DynamoDB] ERROR: {e}")
        return {
            'exists': False,
            'items': [],
            'error': str(e)
        }


def add_hash_to_item(ies_path: str, content_hash: str) -> bool:
    """
    Add content_hash field to an existing DynamoDB item.

    Args:
        ies_path: S3 path (partition key)
        content_hash: SHA-256 hash to add

    Returns:
        True if successful, False otherwise
    """
    print(f"\n[DynamoDB] Adding hash to item: {ies_path}")
    print(f"           Hash: {content_hash[:16]}...")

    try:
        response = dynamodb.update_item(
            TableName=TABLE_NAME,
            Key={
                'ies_path': {'S': ies_path}
            },
            UpdateExpression='SET content_hash = :hash',
            ExpressionAttributeValues={
                ':hash': {'S': content_hash}
            },
            ReturnValues='ALL_NEW'
        )

        print(f"[DynamoDB] [OK] Hash added successfully")
        return True

    except Exception as e:
        print(f"[DynamoDB] ERROR: {e}")
        return False


def get_item_by_path(ies_path: str) -> dict:
    """
    Get a DynamoDB item by ies_path.

    Args:
        ies_path: S3 path (partition key)

    Returns:
        Item dict or None if not found
    """
    try:
        response = dynamodb.get_item(
            TableName=TABLE_NAME,
            Key={
                'ies_path': {'S': ies_path}
            }
        )

        return response.get('Item')

    except Exception as e:
        print(f"[DynamoDB] ERROR: {e}")
        return None


# ==============================================================================
# Test Functions
# ==============================================================================

def test_with_ies_files():
    """
    Test the hash + DynamoDB workflow with real IES files.
    """
    print("=" * 80)
    print("IES Content Hash + DynamoDB Test")
    print("=" * 80)

    # Test files
    file1 = r"c:\Users\aisaa\Downloads\LeotekIESFiles\GCJ G_3000K WW\IES GCJ2-20G-MV-WW-3-XX-1A 060515.ies"
    file2 = r"c:\Users\aisaa\Downloads\LeotekIESFiles\GCJ G_3000K WW\IES GCJ1-20G-MV-WW-3-XX-700 060815.ies"

    # Compute hashes
    print("\n" + "-" * 80)
    print("STEP 1: Compute Content Hashes")
    print("-" * 80)

    file1_name = file1.split('\\')[-1]
    print(f"\nFile 1: {file1_name}")
    hash1 = compute_ies_content_hash(file1, normalize_units_to="meters")
    print(f"Hash: {hash1}")

    file2_name = file2.split('\\')[-1]
    print(f"\nFile 2: {file2_name}")
    hash2 = compute_ies_content_hash(file2, normalize_units_to="meters")
    print(f"Hash: {hash2}")

    # Check if hashes are same or different
    if hash1 == hash2:
        print("\n[!] Files have IDENTICAL photometric content!")
    else:
        print("\n[OK] Files have DIFFERENT photometric content")

    # Check if hashes exist in DynamoDB
    print("\n" + "-" * 80)
    print("STEP 2: Check if Hashes Exist in DynamoDB")
    print("-" * 80)

    result1 = check_hash_exists(hash1)
    result2 = check_hash_exists(hash2)

    # Summary
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    print(f"\nFile 1: {file1_name}")
    print(f"  Hash: {hash1[:16]}...")
    print(f"  Exists in DB: {result1['exists']}")

    print(f"\nFile 2: {file2_name}")
    print(f"  Hash: {hash2[:16]}...")
    print(f"  Exists in DB: {result2['exists']}")

    print("\n" + "=" * 80)
    print("WORKFLOW LOGIC")
    print("=" * 80)

    if result1['exists']:
        print(f"\nFile 1: SKIP TRAINING - Use existing model")
    else:
        print(f"\nFile 1: TRAIN - Hash not found in completed jobs")

    if result2['exists']:
        print(f"File 2: SKIP TRAINING - Use existing model")
    else:
        print(f"File 2: TRAIN - Hash not found in completed jobs")

    print("\n" + "=" * 80)
    print("TEST COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    test_with_ies_files()
