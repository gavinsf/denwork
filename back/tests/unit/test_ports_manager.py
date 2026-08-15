"""
Tests for PortManager

Run with:
    pytest test_ports_manager.py -v
"""
import json

import pytest

from modules.ports_manager import PortsManager
import modules.ports_manager as ports_manager_module

@pytest.fixture
def ports_file(tmp_path, monkeypatch):
    """
    Changes module's PORTS_FILE constant to a temp path.
    """
    tmp_file = tmp_path / "ports.json"
    monkeypatch.setattr(ports_manager_module, "PORTS_FILE", tmp_file)
    return tmp_file

@pytest.fixture
def manager():
    return PortsManager()


class TestLoadPorts():
    def test_creates_file_if_missing(self, ports_file, manager):
        assert not ports_file.exists()
        result = manager.load_ports()
        assert result == {}
        assert ports_file.exists()

    def test_load_existing_port(self, ports_file, manager):
        ports_file.write_text(json.dumps({"test-service": 3000}))
        result = manager.load_ports()
        assert result == {"test-service": 3000}