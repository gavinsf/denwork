"""
Tests for PortManager

Run with:
    pytest test_ports_manager.py -v
"""
import json, os

import pytest

from modules.ports_manager import PortsManager
import modules.ports_manager as ports_manager_module

PORTS_FILE = "PORTS_FILE"

@pytest.fixture
def ports_file(tmp_path, monkeypatch):
    """
    Changes module's PORTS_FILE constant to a temp path.
    """
    tmp_file = tmp_path / "registry.json"
    monkeypatch.setattr(ports_manager_module, PORTS_FILE, tmp_file)
    return tmp_file

@pytest.fixture
def manager(ports_file):
    return PortsManager()


class TestAllocatePort():
    def test_allocation_successful(self, manager):
        port = manager.allocate("1")
        assert manager.registry[str(port)]

    def test_max_free_ports_error(self, manager):
        manager.port_range = (6001, 6000)

        with pytest.raises(RuntimeError):
            manager.allocate("too_much")


class TestHeartBeat():
    def test_wrong_id(self, manager):
        port = manager.allocate("1")
        assert manager.heartbeat(str(port), "0") is False

    def test_right_id(self, manager):
        port = manager.allocate("1")
        assert manager.heartbeat(str(port), "1") is True

    def test_no_port(self, manager):
        assert manager.heartbeat(0, 0) is False


class TestReapDead():
    def test_reaping_dead_port(self, manager):
        manager.heartbeat_timeout = 0
        port = manager.allocate("1")
        manager.reap_dead()
        assert str(port) not in manager.registry

    def test_reaping_multiple_dead_ports(self, manager):
        ids = [1, 2, 3, 4, 5]
        ports = []
        for id in ids:
            ports.append(manager.allocate(id))
        manager.heartbeat_timeout = 0
        for port in ports:
            assert port in manager.registry
        manager.reap_dead()
        for port in ports:
            assert str(port) not in manager.registry

    def test_port_still_alive(self, manager):
        port = manager.allocate("1")
        manager.heartbeat_timeout = 2
        manager.reap_dead()
        assert port in manager.registry

class TestReleasePort():
    def test_release_port(self, manager):
        port = manager.allocate("1")
        manager.release_port(port)
        assert port not in manager.registry

class TestLoadAndReconcile():
    def test_loads_valid_json(self, manager, tmp_path):
        registry_path = tmp_path / "registry.json"
        registry_path.write_text(json.dumps({"5000": {"owner_id": "1"}}))
        manager.registry_path = str(registry_path)

        result = manager._load_and_reconcile()

        assert result == {"5000": {"owner_id": "1"}}

    def test_missing_file_returns_empty_dict(self, manager, tmp_path):
        registry_path = tmp_path / "does_not_exist.json"
        manager.registry_path = str(registry_path)

        result = manager._load_and_reconcile()

        assert result == {}

    def test_corrupt_json_renames_file_and_returns_empty_dict(self, manager, tmp_path):
        registry_path = tmp_path / "registry.json"
        registry_path.write_text("{not valid json!!!")
        manager.registry_path = str(registry_path)

        result = manager._load_and_reconcile()

        assert result == {}
        # original file should be gone
        assert not registry_path.exists()
        # a corrupt-suffixed copy should exist instead
        corrupt_files = list(tmp_path.glob("registry.json.corrupt.*"))
        assert len(corrupt_files) == 1

    def test_corrupt_file_contents_preserved(self, manager, tmp_path):
        registry_path = tmp_path / "registry.json"
        original_content = "{not valid json!!!"
        registry_path.write_text(original_content)
        manager.registry_path = str(registry_path)

        manager._load_and_reconcile()

        corrupt_files = list(tmp_path.glob("registry.json.corrupt.*"))
        assert corrupt_files[0].read_text() == original_content


class TestCrashRecovery():
    def test_load_and_reconcile_after_instance_deletion(self, tmp_path):
        registry_path = tmp_path / "registry.json"

        manager1 = PortsManager(registry_path=registry_path)
        port = manager1.allocate("1")
        del manager1

        manager2 = PortsManager(registry_path=registry_path)
        assert str(port) in manager2.registry

    def test_multiple_load_and_reconcile_after_instance_deletion(self, tmp_path):
        registry_path = tmp_path / "registry.json"
        manager1 = PortsManager(registry_path=registry_path)

        ports = []
        ids = ["1", "2", "3"]
        for id in ids:
            ports.append(manager1.allocate(id))
        del manager1

        manager2 = PortsManager(registry_path=registry_path)
        for port in ports:
            assert str(port) in manager2.registry

    def test_heartbeat_data_survives_crash(self, tmp_path):
        registry_path = tmp_path / "registry.json"

        manager1 = PortsManager(registry_path=registry_path)
        port = manager1.allocate("1")
        manager1.heartbeat(port, "1")
        last_heartbeat = manager1.registry[port]["last_heartbeat"]
        del manager1

        manager2 = PortsManager(registry_path=registry_path)
        assert manager2.registry[str(port)]["last_heartbeat"] == last_heartbeat