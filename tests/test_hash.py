"""
Tests for ies-hash package.
"""

import os
import shutil
import tempfile
from pathlib import Path

import pytest

from ies_hash import (
    compute_ies_content_hash,
    parse_ies_to_struct,
    canonicalize_ies_struct,
    hash_canonical_ies,
)


# Sample IES file content for testing
SAMPLE_IES_CONTENT = """IESNA:LM-63-2002
[TEST]TEST123
[MANUFAC]Test Manufacturer
[LUMCAT]TEST-FIXTURE-001
TILT=NONE
1 1000 1.0 3 4 1 2 0.5 0.5 0.1
1 1 100
0.0 45.0 90.0
0.0 90.0 180.0 270.0
100.0 200.0 150.0
100.0 200.0 150.0
100.0 200.0 150.0
100.0 200.0 150.0
"""

SAMPLE_IES_CONTENT_WITH_PROCESSED = """IESNA:LM-63-2002
[TEST]TEST123
[MANUFAC]Test Manufacturer
[LUMCAT]TEST-FIXTURE-001
[PROCESSED] Optimized for Photometrics AI/EvariLUX - 50% ray reduction applied on 2025-12-24 01:59:26
TILT=NONE
1 1000 1.0 3 4 1 2 0.5 0.5 0.1
1 1 100
0.0 45.0 90.0
0.0 90.0 180.0 270.0
100.0 200.0 150.0
100.0 200.0 150.0
100.0 200.0 150.0
100.0 200.0 150.0
"""


@pytest.fixture
def temp_ies_file():
    """Create a temporary IES file for testing."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.ies', delete=False) as f:
        f.write(SAMPLE_IES_CONTENT)
        temp_path = f.name
    yield temp_path
    os.unlink(temp_path)


@pytest.fixture
def temp_ies_file_with_processed():
    """Create a temporary IES file with [PROCESSED] header."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.ies', delete=False) as f:
        f.write(SAMPLE_IES_CONTENT_WITH_PROCESSED)
        temp_path = f.name
    yield temp_path
    os.unlink(temp_path)


class TestParseIesToStruct:
    """Tests for parse_ies_to_struct function."""

    def test_parses_version(self, temp_ies_file):
        result = parse_ies_to_struct(temp_ies_file)
        assert result['version'] == 'IESNA:LM-63-2002'

    def test_parses_metadata(self, temp_ies_file):
        result = parse_ies_to_struct(temp_ies_file)
        assert result['metadata']['TEST'] == 'TEST123'
        assert result['metadata']['MANUFAC'] == 'Test Manufacturer'

    def test_parses_tilt(self, temp_ies_file):
        result = parse_ies_to_struct(temp_ies_file)
        assert result['tilt'] == 'NONE'
        assert result['tilt_data'] is None

    def test_parses_lamp_params(self, temp_ies_file):
        result = parse_ies_to_struct(temp_ies_file)
        assert result['num_lamps'] == 1
        assert result['lumens_per_lamp'] == 1000.0
        assert result['candela_multiplier'] == 1.0

    def test_parses_angles(self, temp_ies_file):
        result = parse_ies_to_struct(temp_ies_file)
        assert len(result['vertical_angles']) == 3
        assert len(result['horizontal_angles']) == 4

    def test_parses_candela_values(self, temp_ies_file):
        result = parse_ies_to_struct(temp_ies_file)
        assert result['candela_values'].shape == (4, 3)


class TestCanonicalizeIesStruct:
    """Tests for canonicalize_ies_struct function."""

    def test_excludes_metadata(self, temp_ies_file):
        ies_struct = parse_ies_to_struct(temp_ies_file)
        canonical = canonicalize_ies_struct(ies_struct)
        assert 'metadata' not in canonical
        assert 'filename' not in canonical
        assert 'file_modified_date' not in canonical

    def test_includes_photometric_data(self, temp_ies_file):
        ies_struct = parse_ies_to_struct(temp_ies_file)
        canonical = canonicalize_ies_struct(ies_struct)
        assert 'vertical_angles' in canonical
        assert 'horizontal_angles' in canonical
        assert 'candela_values' in canonical
        assert 'num_lamps' in canonical

    def test_precision_rounding(self, temp_ies_file):
        ies_struct = parse_ies_to_struct(temp_ies_file)
        canonical = canonicalize_ies_struct(ies_struct, precision=2)
        # All values should be rounded to 2 decimal places
        for val in canonical['vertical_angles']:
            assert round(val, 2) == val


class TestHashCanonicalIes:
    """Tests for hash_canonical_ies function."""

    def test_returns_64_char_hex(self, temp_ies_file):
        ies_struct = parse_ies_to_struct(temp_ies_file)
        canonical = canonicalize_ies_struct(ies_struct)
        hash_val = hash_canonical_ies(canonical)
        assert len(hash_val) == 64
        assert all(c in '0123456789abcdef' for c in hash_val)

    def test_deterministic(self, temp_ies_file):
        ies_struct = parse_ies_to_struct(temp_ies_file)
        canonical = canonicalize_ies_struct(ies_struct)
        hash1 = hash_canonical_ies(canonical)
        hash2 = hash_canonical_ies(canonical)
        assert hash1 == hash2


class TestComputeIesContentHash:
    """Tests for compute_ies_content_hash function."""

    def test_returns_valid_hash(self, temp_ies_file):
        hash_val = compute_ies_content_hash(temp_ies_file)
        assert len(hash_val) == 64
        assert all(c in '0123456789abcdef' for c in hash_val)

    def test_same_content_same_hash(self, temp_ies_file):
        """Files with same content should produce same hash."""
        hash1 = compute_ies_content_hash(temp_ies_file)
        hash2 = compute_ies_content_hash(temp_ies_file)
        assert hash1 == hash2

    def test_filename_independence(self):
        """Different filenames with same content should produce same hash."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create two files with same content but different names
            file1 = Path(tmpdir) / "light_v1.ies"
            file2 = Path(tmpdir) / "COMPLETELY_DIFFERENT_NAME.ies"

            file1.write_text(SAMPLE_IES_CONTENT)
            file2.write_text(SAMPLE_IES_CONTENT)

            hash1 = compute_ies_content_hash(str(file1))
            hash2 = compute_ies_content_hash(str(file2))

            assert hash1 == hash2

    def test_processed_header_ignored(self, temp_ies_file, temp_ies_file_with_processed):
        """[PROCESSED] header should be ignored in hash computation."""
        hash_without = compute_ies_content_hash(temp_ies_file)
        hash_with = compute_ies_content_hash(temp_ies_file_with_processed)

        # Both should produce the same hash because [PROCESSED] is metadata
        assert hash_without == hash_with

    def test_different_content_different_hash(self):
        """Files with different content should produce different hashes."""
        different_content = SAMPLE_IES_CONTENT.replace("100.0", "999.0")

        with tempfile.TemporaryDirectory() as tmpdir:
            file1 = Path(tmpdir) / "file1.ies"
            file2 = Path(tmpdir) / "file2.ies"

            file1.write_text(SAMPLE_IES_CONTENT)
            file2.write_text(different_content)

            hash1 = compute_ies_content_hash(str(file1))
            hash2 = compute_ies_content_hash(str(file2))

            assert hash1 != hash2
