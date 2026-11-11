import json
import socket
import subprocess
import threading
import time
from .config import ROOT, settings
from .contracts import references_safe


class MockManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.session = None

    def _stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        if self.process and self.process.stdin:
            self.process.stdin.close()
        self.process = None
        self.session = None

    def stop(self):
        with self.lock:
            self._stop()

    def status(self):
        with self.lock:
            if self.session and (
                time.time() > self.session["expires"] or self.process is None or self.process.poll() is not None
            ):
                self._stop()
            return self.session

    def activate(self, pid, artifact):
        if not artifact["valid"] or not references_safe(artifact["openapi"]):
            raise ValueError("Only valid, self-contained contracts can be mocked")
        with self.lock:
            self._stop()
            cli = ROOT / "node_modules/@stoplight/prism-cli/dist/index.js"
            if not cli.exists():
                raise ValueError("Install root Node dependencies to use Prism")
            path = settings.data_dir / "active-mock.json"
            spec = json.loads(json.dumps(artifact["openapi"]))
            spec["servers"] = [{"url": f"http://127.0.0.1:{settings.mock_port}"}]
            path.write_text(json.dumps(spec), encoding="utf-8")
            # Port conflicts are reported before spawning, never reuse an unknown server.
            with socket.socket() as probe:
                try:
                    probe.bind((settings.mock_host, settings.mock_port))
                except OSError as exc:
                    raise ValueError("Mock port is already in use. Stop that service or change MOCK_PORT.") from exc
            self.process = subprocess.Popen(
                [
                    settings.node_binary,
                    str(ROOT / "tooling/prism-runner.cjs"),
                    "mock",
                    str(path),
                    "-h",
                    settings.mock_host,
                    "-p",
                    str(settings.mock_port),
                    "--cors=false",
                    "--multiprocess=false",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    self._stop()
                    raise ValueError("Prism could not start for this contract")
                try:
                    with socket.create_connection((settings.mock_host, settings.mock_port), timeout=0.1):
                        self.session = {
                            "project_id": pid,
                            "version": artifact["version"],
                            "origin": f"http://127.0.0.1:{settings.mock_port}",
                            "expires": time.time() + settings.mock_ttl_seconds,
                        }
                        return self.session
                except OSError:
                    time.sleep(0.1)
            self._stop()
            raise ValueError("Mock startup timed out")


manager = MockManager()
