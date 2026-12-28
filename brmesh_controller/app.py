"""BLE control, scanning, and pairing for BRMesh lights.

The Home Assistant custom integration talks to this process over the small
local HTTP API below.  Keeping the radio process separate is necessary on HA
OS, where the add-on has the host Bluetooth permissions but Home Assistant's
container does not.
"""

from __future__ import annotations

import json
import logging
import os
import http.server
import queue
import secrets
import signal
import socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from brmesh_protocol import (
    BluezAdvertiser,
    BluezScanner,
    BtmgmtAdvertiser,
    HciAdvertiser,
    FastConBuilder,
    LightCommandState,
    is_light_type,
    parse_discovery,
    parse_heartbeat,
    parse_key,
)


VERSION = "0.9.0"
PROXY_MAGIC = b"BRM1"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
LOG = logging.getLogger("brmesh-controller")


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"missing environment variable {name}")
    return value


def env_bool(name: str, default: bool) -> bool:
    return env(name, str(default)).lower() in {"1", "true", "yes", "on"}


@dataclass
class ManagedLight:
    uid: str
    name: str
    address: int
    device_type: int = 0
    device_id: str = ""
    device_key: str = ""
    state: LightCommandState = field(default_factory=LightCommandState, repr=False)

    def saved(self) -> dict:
        return {
            "uid": self.uid,
            "name": self.name,
            "address": self.address,
            "device_type": self.device_type,
            "device_id": self.device_id,
            "device_key": self.device_key,
        }


class RemoteProxyTransport:
    """Send FastCon frames to optional Wi-Fi BLE proxies over UDP."""

    def __init__(self, addresses: str, listen_port: int, callback) -> None:
        self.targets: list[tuple[str, int]] = []
        for value in addresses.split(","):
            value = value.strip()
            if not value:
                continue
            host, separator, port = value.rpartition(":")
            if not separator or not host:
                raise RuntimeError(f"proxy address must be HOST:PORT, got {value!r}")
            self.targets.append((host, int(port)))
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.listen_port = listen_port
        self.callback = callback
        self.receiver: threading.Thread | None = None

    @property
    def enabled(self) -> bool:
        return bool(self.targets)

    def start(self) -> None:
        if not self.enabled:
            return
        self.socket.bind(("0.0.0.0", self.listen_port))
        self.receiver = threading.Thread(target=self.receive, name="proxy-receiver", daemon=True)
        self.receiver.start()
        LOG.info("Using %d remote BLE proxy/proxies; listening on UDP %d", len(self.targets), self.listen_port)

    def send(self, frame: bytes, scan: bool = False) -> None:
        # S marks an explicit HA pairing scan. Normal light commands retain
        # the original 28-byte BRM1 + frame packet format.
        packet = PROXY_MAGIC + (b"S" if scan else b"") + frame
        for target in self.targets:
            # UDP has no delivery guarantee. Send a short burst; the proxy
            # deduplicates identical frames before placing them in its queue.
            for attempt in range(3):
                self.socket.sendto(packet, target)
                if attempt != 2:
                    time.sleep(0.02)

    def receive(self) -> None:
        while True:
            try:
                packet, _address = self.socket.recvfrom(512)
                if len(packet) < 6 or not packet.startswith(PROXY_MAGIC + b"A"):
                    continue
                rssi = int.from_bytes(packet[5:6], "big", signed=True)
                payload = packet[6:]
                if len(payload) == 24:
                    self.callback(payload, rssi)
            except OSError:
                return
            except Exception:
                LOG.exception("Remote BLE proxy packet failed")

    def close(self) -> None:
        self.socket.close()


class MultiAdvertiser:
    """Use the local HCI adapter and any configured remote proxies."""

    def __init__(self, local, remote: RemoteProxyTransport) -> None:
        self.local = local
        self.remote = remote

    def send(self, frame: bytes, scan: bool = False) -> None:
        local_error = None
        try:
            self.local.send(frame)
        except Exception as error:
            local_error = error
            LOG.warning("Local HCI transmission failed; trying remote proxy: %s", error)
        if self.remote.enabled:
            self.remote.send(frame, scan=scan)
        elif local_error is not None:
            raise local_error


class Bridge:
    def __init__(self) -> None:
        self.store_path = Path(env("BRMESH_STORE_PATH", "/data/devices.json"))
        self.key = self.load_mesh_key()
        self.adapter = int(env("BRMESH_ADAPTER_INDEX", "0"))
        self.duration = float(env("BRMESH_ADVERTISE_SECONDS", "1.0"))
        self.api_token = env("BRMESH_API_TOKEN", "")
        self.api_port = int(env("BRMESH_API_PORT", "8099"))
        proxy_addresses = env("BRMESH_PROXY_ADDRESSES", "")
        proxy_listen_port = int(env("BRMESH_PROXY_LISTEN_PORT", "18181"))
        self.lock = threading.RLock()
        self.scanner_ready = threading.Event()
        self.builder = FastConBuilder(secrets.randbelow(254) + 1)
        self.jobs: queue.Queue[tuple] = queue.Queue(maxsize=32)
        self.command_condition = threading.Condition()
        self.pending_commands: dict[int, bytes] = {}
        self.scan_lock = threading.Lock()
        self.pending_binds: dict[int, str] = {}
        self.bound_uids: set[str] = set()
        self.last_bind: dict[str, float] = {}
        self.unknown_devices: set[str] = set()
        self.ignored_devices: set[str] = set()
        self.lights = self.load_lights()

        self.remote_proxy = RemoteProxyTransport(proxy_addresses, proxy_listen_port, self.handle_advertisement)
        self.advertiser = MultiAdvertiser(HciAdvertiser(self.duration, self.adapter), self.remote_proxy)

        self.scanner = BluezScanner(
            self.adapter, self.handle_advertisement, self.scanner_ready.set
        )
        self.httpd = http.server.ThreadingHTTPServer(
            ("0.0.0.0", self.api_port), self._api_handler()
        )

    def load_mesh_key(self) -> bytes:
        key_path = self.store_path.with_name("mesh_key")
        try:
            return parse_key(key_path.read_text().strip())
        except FileNotFoundError:
            legacy = os.environ.get("BRMESH_LEGACY_MESH_KEY", "")
            if legacy:
                key = parse_key(legacy)
                LOG.info("Migrating the existing configured mesh key to persistent storage")
            else:
                key = secrets.token_bytes(4)
                LOG.info("Generated and persisted a new random BRMesh mesh key")
            key_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = key_path.with_suffix(".tmp")
            temporary.write_text(key.hex())
            os.chmod(temporary, 0o600)
            os.replace(temporary, key_path)
            return key
        except (OSError, ValueError) as error:
            raise RuntimeError(f"could not load mesh key from {key_path}: {error}") from error

    def load_lights(self) -> list[ManagedLight]:
        lights: list[ManagedLight] = []
        try:
            raw = json.loads(self.store_path.read_text())
            for item in raw.get("lights", []):
                lights.append(
                    ManagedLight(
                        uid=str(item["uid"]),
                        name=str(item["name"]),
                        address=int(item["address"]),
                        device_type=int(item.get("device_type", 0)),
                        device_id=str(item.get("device_id", "")),
                        device_key=str(item.get("device_key", "")),
                    )
                )
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as error:
            LOG.error("Could not load %s: %s", self.store_path, error)

        return lights

    def save_lights(self, lights: list[ManagedLight] | None = None) -> None:
        if lights is None:
            lights = self.lights
        payload = json.dumps({"version": 1, "lights": [light.saved() for light in lights]})
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.store_path.with_suffix(".tmp")
            temporary.write_text(payload)
            os.replace(temporary, self.store_path)
        except OSError as error:
            LOG.error("Could not save paired lights to %s: %s", self.store_path, error)

    def light_json(self, light: ManagedLight) -> dict:
        return {"uid": light.uid, "name": light.name, "address": light.address,
                "device_type": light.device_type, "paired": bool(light.device_id and light.device_key),
                "state": "on" if light.state.is_on else "off",
                "brightness": round(light.state.brightness * 255 / 100),
                "color_mode": light.state.mode}

    def publish_light(self, light: ManagedLight) -> None:
        """Compatibility hook for discovery code; native HA polls status."""

    def _api_handler(self):
        bridge = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                LOG.info("HTTP: " + fmt, *args)

            def authorized(self):
                return not bridge.api_token or self.headers.get("Authorization") == f"Bearer {bridge.api_token}"

            def reply(self, status, value):
                body = json.dumps(value).encode()
                self.send_response(status); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

            def do_GET(self):
                if not self.authorized(): return self.reply(401, {"error": "unauthorized"})
                if self.path != "/api/status": return self.reply(404, {"error": "not found"})
                with bridge.lock: lights = [bridge.light_json(light) for light in bridge.lights]
                self.reply(200, {"version": VERSION, "lights": lights})

            def do_POST(self):
                if not self.authorized(): return self.reply(401, {"error": "unauthorized"})
                length = int(self.headers.get("Content-Length", "0"))
                try: payload = json.loads(self.rfile.read(length) or b"{}")
                except (ValueError, TypeError): return self.reply(400, {"error": "invalid JSON"})
                if self.path == "/api/scan":
                    bridge.ignored_devices.clear()
                    bridge.start_scan(source="Home Assistant"); return self.reply(202, {"ok": True})
                prefix = "/api/light/"
                if not self.path.startswith(prefix) or not self.path.endswith("/command"):
                    return self.reply(404, {"error": "not found"})
                uid = self.path[len(prefix):-len("/command")]
                with bridge.lock: light = next((item for item in bridge.lights if item.uid == uid), None)
                if light is None: return self.reply(404, {"error": "unknown light"})
                try: command = light.state.command_from_json(payload)
                except (KeyError, TypeError, ValueError) as error: return self.reply(400, {"error": str(error)})
                bridge.enqueue(("light", light.address, command)); self.reply(202, {"ok": True})

            def do_DELETE(self):
                if not self.authorized(): return self.reply(401, {"error": "unauthorized"})
                prefix = "/api/light/"
                if not self.path.startswith(prefix): return self.reply(404, {"error": "not found"})
                uid = self.path[len(prefix):]
                with bridge.lock:
                    original = len(bridge.lights)
                    bridge.lights = [light for light in bridge.lights if light.uid != uid]
                    removed = len(bridge.lights) != original
                    if removed:
                        bridge.ignored_devices.add(uid)
                        bridge.pending_binds = {address: value for address, value in bridge.pending_binds.items() if value != uid}
                        bridge.bound_uids.discard(uid)
                        bridge.save_lights()
                self.reply(200 if removed else 404, {"removed": removed})
        return Handler

    def enqueue(self, job: tuple) -> None:
        if job[0] == "light":
            with self.command_condition:
                self.pending_commands[job[1]] = job[2]
                self.command_condition.notify()
            return
        try:
            self.jobs.put_nowait(job)
            with self.command_condition:
                self.command_condition.notify()
        except queue.Full:
            LOG.error("Bluetooth command queue is full; dropping %s", job[0])

    def start_scan(self, source: str) -> None:
        if not self.scanner_ready.wait(timeout=5):
            LOG.warning("BLE receiver is not ready; transmitting scan anyway")
        if not self.scan_lock.acquire(blocking=False):
            LOG.info("A pairing scan is already running")
            return
        LOG.info("Scanning for FastCon lights in pairing mode (%s)", source)
        def burst() -> None:
            try:
                # A light only advertises its discovery record briefly after
                # power-on. Repeat the scan for several seconds so a physical
                # power switch does not have to be synchronized to one packet.
                for _ in range(8):
                    self.enqueue(("scan",))
                    time.sleep(max(0.25, self.duration / 2))
            finally:
                self.scan_lock.release()
        threading.Thread(target=burst, name="pairing-scan", daemon=True).start()

    def next_address(self, preferred: int) -> int | None:
        used = {light.address for light in self.lights}
        if 1 <= preferred <= 255 and preferred not in used:
            return preferred
        return next((address for address in range(1, 256) if address not in used), None)

    def queue_bind(self, light: ManagedLight) -> bool:
        if not light.device_id or not light.device_key:
            return False
        now = time.monotonic()
        if now - self.last_bind.get(light.uid, 0) < 3:
            return False
        self.last_bind[light.uid] = now
        self.pending_binds[light.address] = light.uid
        self.enqueue(
            (
                "bind",
                bytes.fromhex(light.device_id),
                light.address,
                bytes.fromhex(light.device_key),
                0,
            )
        )
        return True

    def handle_advertisement(self, payload: bytes, rssi: int) -> None:
        heartbeat = parse_heartbeat(payload, self.key)
        if heartbeat is not None:
            with self.lock:
                uid = self.pending_binds.pop(heartbeat.address, None)
                if uid is not None:
                    self.bound_uids.add(uid)
                    light = next((item for item in self.lights if item.uid == uid), None)
                    if light is not None:
                        LOG.info(
                            "%s joined the mesh at address %d",
                            light.name,
                            heartbeat.address,
                        )
            return

        discovery = parse_discovery(payload)
        if discovery is None:
            return
        did = discovery.device_id.hex()
        if did in self.ignored_devices:
            return
        if not is_light_type(discovery.device_type):
            if did not in self.unknown_devices:
                self.unknown_devices.add(did)
                LOG.info(
                    "Ignoring non-light FastCon device %s (type %d)",
                    did,
                    discovery.device_type,
                )
            return

        with self.lock:
            light = next((item for item in self.lights if item.device_id == did), None)
            if light is None:
                light = next(
                    (
                        item
                        for item in self.lights
                        if not item.device_id
                        and discovery.reported_address == item.address
                    ),
                    None,
                )
            if light is None:
                address = self.next_address(discovery.reported_address)
                if address is None:
                    LOG.error("No unused FastCon mesh address is available for %s", did)
                    return
                light = ManagedLight(
                    uid=did,
                    name=f"Light {discovery.device_id[-2:].hex().upper()}",
                    address=address,
                )
                self.lights.append(light)
                LOG.info(
                    "Discovered new FastCon light %s (type %d, address %d, %d dBm)",
                    did,
                    discovery.device_type,
                    discovery.reported_address,
                    rssi,
                )

            changed = (
                light.device_id != did
                or light.device_key != discovery.device_key.hex()
                or light.device_type != discovery.device_type
            )
            light.device_id = did
            light.device_key = discovery.device_key.hex()
            light.device_type = discovery.device_type
            if changed:
                self.save_lights()
                self.publish_light(light)

            if light.uid not in self.bound_uids:
                if self.queue_bind(light):
                    LOG.info("Pairing %s to mesh address %d", light.name, light.address)
            else:
                LOG.info(
                    "Found %s at %d dBm; already paired, skipping re-pair",
                    light.name,
                    rssi,
                )

    def worker(self) -> None:
        while True:
            try:
                job = self.jobs.get_nowait()
            except queue.Empty:
                with self.command_condition:
                    while not self.pending_commands and self.jobs.empty():
                        self.command_condition.wait()
                    if self.pending_commands and self.jobs.empty():
                        address, command = self.pending_commands.popitem()
                        job = ("light", address, command)
                    else:
                        job = self.jobs.get_nowait()
            try:
                if job[0] == "scan":
                    frame = self.builder.scan()
                    description = "FastCon discovery scan"
                elif job[0] == "bind":
                    _, device_id, address, device_key, attempt = job
                    frame = self.builder.bind(device_id, address, self.key, device_key)
                    description = f"pairing command for address {address}"
                else:
                    _, address, command = job
                    frame = self.builder.light(address, self.key, command)
                    description = f"light command to address {address}"
                self.advertiser.send(frame, scan=(job[0] == "scan"))
                LOG.info("Sent %s", description)
                if job[0] == "bind" and attempt == 0:
                    _, device_id, address, device_key, _ = job
                    threading.Thread(target=self.retry_bind, args=(device_id, address, device_key), daemon=True).start()
            except Exception:
                LOG.exception("Bluetooth transmission failed")
            finally:
                if job[0] != "light":
                    self.jobs.task_done()

    def retry_bind(self, device_id: bytes, address: int, device_key: bytes) -> None:
        for attempt in range(1, 5):
            time.sleep(1.0)
            with self.lock:
                if address not in self.pending_binds:
                    return
            self.enqueue(("bind", device_id, address, device_key, attempt))

    def scanner_worker(self) -> None:
        try:
            self.scanner.run()
        except Exception:
            LOG.exception("Bluetooth discovery receiver failed")

    def run(self) -> None:
        self.remote_proxy.start()
        threading.Thread(
            target=self.scanner_worker, name="bluetooth-scanner", daemon=True
        ).start()
        threading.Thread(
            target=self.worker, name="bluetooth-worker", daemon=True
        ).start()
        LOG.info("Loaded %d light(s); native API listening on port %d", len(self.lights), self.api_port)
        threading.Thread(target=self.httpd.serve_forever, name="native-api", daemon=True).start()
        while True:
            time.sleep(3600)


def main() -> None:
    bridge = Bridge()

    def stop(signum, frame) -> None:
        bridge.httpd.shutdown()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    bridge.run()


if __name__ == "__main__":
    main()
