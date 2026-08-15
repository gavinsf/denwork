import json
from pathlib import Path

PORTS_FILE = Path("../data/ports.json")

class PortsManager:
    """
    Manages id: port pairs
    Saves id: port in JSON
    """
    def __init__(self, default_port=3000):
        self.default_port = default_port
    
    def get_port(self, id: str) -> int:
        ports = self.load_ports()
        if id in ports:
            return ports[id]
        return -1

    def save_ports(self, ports: dict):
        PORTS_FILE.write_text(json.dumps(ports, indent=2))

    def load_ports(self):
        if PORTS_FILE.exists():
            with open(PORTS_FILE) as f:
                return json.load(f)
        self._create_ports_file()
        return {}

    def _create_ports_file(self):
        with open(PORTS_FILE, "w") as f:
            json.dump({}, f)

ports_manager = PortsManager()