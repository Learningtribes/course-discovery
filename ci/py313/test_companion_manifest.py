"""Companion manifest guards (graduated edx-drf-extensions is recorded under pypi_pins)."""
import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent / 'companions' / 'manifest.json'


def test_no_companion_sdists_remain():
    data = json.loads(MANIFEST.read_text())
    assert data['packages'] == []


def test_edx_drf_extensions_pypi_pin_documents_graduation():
    data = json.loads(MANIFEST.read_text())
    pins = {record['name']: record for record in data.get('pypi_pins', [])}
    assert pins['edx-drf-extensions']['version'] == '10.11.0'