"""Run the current four-page release contract and preserved scientific/API checks.

Historical design tests in the repository target retired pages and styles. The
explicit inventory below is the maintained acceptance suite, not all of pytest.
"""
import sys
import pytest

TESTS = ['tests/test_scholytics.py::'+name for name in (
    'TestApi','TestBackend','TestDataset','TestScoring','TestSpatial','TestPrivateGeometry',
)]
TESTS += ['tests/test_scholytics.py::TestRealData::'+name for name in (
    'test_release_manifest','test_raw_hash_inventory','test_catalog_field',
    'test_all_school_invariants','test_snapshot_modes','test_real_borough',
    'test_real_grade','test_layers','test_all_filtered_map_points',
)]
TESTS += ['tests/test_scholytics.py::TestFinalRelease::'+name for name in (
    'test_geocode_validation_privacy','test_geocode_malformed_provider_records',
    'test_default_and_explicit_research_mode',
)]
TESTS += [
    'tests/test_cinematic_current.py','tests/test_institutional.py','tests/test_mobile_dock.py',
    'tests/test_frontend_build.py','tests/test_release_integrity.py','tests/test_public_profiles.py',
    'tests/test_final_polish.py','tests/test_engineering_hardening.py',
    'tests/test_scholytics.py::TestInventoryAndReadiness::test_offline_preview',
]
if __name__=='__main__':
    raise SystemExit(pytest.main(['-q',*TESTS,*sys.argv[1:]]))
