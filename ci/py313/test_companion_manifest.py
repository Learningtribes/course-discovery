"""Companion manifest guards (graduated edx-drf-extensions is recorded under pypi_pins)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / 'companions' / 'manifest.json'
ARTIFACTS = ROOT / 'companions' / 'artifacts'
REQUIREMENTS = ROOT.parents[1] / 'requirements' / 'py313'
COMPANION_ARTIFACT = 'edx_drf_extensions-10.6.0+hawthorn.1.tar.gz'
PIN_LINE = 'edx-drf-extensions==10.11.0'


def test_no_companion_sdists_remain():
    data = json.loads(MANIFEST.read_text())
    assert data['packages'] == []
    assert list(ARTIFACTS.glob('edx_drf_extensions-*.tar.gz')) == []


def test_edx_drf_extensions_pypi_pin_matches_platform_manifest_shape():
    data = json.loads(MANIFEST.read_text())
    pins = {record['name']: record for record in data.get('pypi_pins', [])}
    assert pins['edx-drf-extensions'] == {
        'name': 'edx-drf-extensions',
        'version': '10.11.0',
        'base_line': '/runtime/delivery-sources/edx_drf_extensions-10.6.0',
    }


def test_locks_and_inputs_use_pypi_pin_only():
    base_in = (REQUIREMENTS / 'base.in').read_text()
    assert PIN_LINE in base_in
    assert '@COMPANIONS_DIR@' not in base_in
    assert COMPANION_ARTIFACT not in base_in

    for lock_name in ('base', 'local', 'production', 'test'):
        text = (REQUIREMENTS / (lock_name + '.txt')).read_text()
        pin_lines = [line for line in text.splitlines() if line.startswith(PIN_LINE)]
        assert len(pin_lines) == 1
        assert '@COMPANIONS_DIR@' not in text
        assert COMPANION_ARTIFACT not in text