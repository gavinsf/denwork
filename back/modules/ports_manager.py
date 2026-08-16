import json
import os
import tempfile
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PORTS_FILE = BASE_DIR / "data" / "ports.json"


class PortsManager:
    """
    PortsManager manages ports for the agents via a heartbeat.
    Agents send heartbeats to prove they're still using the port.
    Agents may claim a port here.

    self.registry = {port : {"owner_id"       : owner_id,
                             "last_heartbeat" : time.time}}
    """

    def __init__(
        self, registry_path=None, port_range=(5000, 6000), heartbeat_timeout=60
    ):
        self.registry_path = registry_path or PORTS_FILE
        self.port_range = port_range
        self._lock = threading.Lock()
        self.registry = self._load_and_reconcile()
        self.heartbeat_timeout = heartbeat_timeout

    def allocate(self, owner_id: str) -> int:
        with self._lock:
            used = set(self.registry)
            for port in range(*self.port_range):
                port = str(port)
                if port not in used:
                    self.registry[port] = {
                        "owner_id": owner_id,
                        "last_heartbeat": time.time(),
                    }
                    self._save()
                    return port
            raise RuntimeError("no free ports")

    def heartbeat(self, port: str, owner_id: str) -> bool:
        with self._lock:
            entry = self.registry.get(port)
            if not entry or entry["owner_id"] != owner_id:
                return False
            entry["last_heartbeat"] = time.time()
            self._save()
            return True

    def reap_dead(self):
        """Called periodically to free ports"""
        with self._lock:
            now = time.time()
            dead = [
                p
                for p, e in self.registry.items()
                if now - e["last_heartbeat"] > self.heartbeat_timeout
            ]
            for p in dead:
                del self.registry[p]
            if dead:
                self._save()

    def release_port(self, port: int):
        self.registry.pop(port, None)
        self._save()

    def _save(self):
        dir_ = os.path.dirname(os.path.abspath(self.registry_path)) or "."
        fd, tmp_path = tempfile.mkstemp(dir=dir_)
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(self.registry, f)
            os.replace(tmp_path, self.registry_path)
        except Exception:
            os.unlink(tmp_path)
            raise

    def _load_and_reconcile(self) -> dict:
        try:
            with open(self.registry_path) as f:
                raw = json.load(f)
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError:
            corrupt_path = f"{self.registry_path}.corrupt.{int(time.time())}"
            os.replace(self.registry_path, corrupt_path)
            return {}
        return raw


ports_manager = PortsManager()
