import app.deepagent.e2b as e2b_module


class FakeStream:
    instances = []

    def __init__(self, sandbox):
        self.sandbox = sandbox
        self.started_with = None
        self.instances.append(self)

    def start(self, *, require_auth):
        self.started_with = require_auth

    def get_auth_key(self):
        return "secret-key"

    def get_url(self, *, auth_key):
        return f"https://stream.example/?password={auth_key}"


class FakeSandbox:
    connected = None
    paused = None
    killed = None

    @property
    def stream(self):
        return self._Sandbox__vnc_server

    @classmethod
    def _cls_connect_sandbox(cls, sandbox_id, timeout=None, api_key=None):
        cls.connected = (sandbox_id, timeout, api_key)
        sandbox = cls()
        sandbox.sandbox_id = sandbox_id
        return sandbox

    @classmethod
    def _cls_pause(cls, sandbox_id, keep_memory=True, api_key=None):
        cls.paused = (sandbox_id, keep_memory, api_key)
        return True

    @classmethod
    def _cls_kill(cls, sandbox_id, api_key=None):
        cls.killed = (sandbox_id, api_key)
        return True


def test_connect_desktop_initializes_stream_support(monkeypatch):
    monkeypatch.setattr(e2b_module, "Sandbox", FakeSandbox, raising=False)
    monkeypatch.setattr(e2b_module, "_VNCServer", FakeStream, raising=False)

    sandbox = e2b_module.connect_desktop("sandbox-1", timeout=45)

    assert FakeSandbox.connected == ("sandbox-1", 45, "test-e2b-key")
    assert sandbox._display == ":0"
    assert sandbox.stream.sandbox is sandbox


def test_stream_url_requires_authentication(monkeypatch):
    FakeStream.instances = []
    monkeypatch.setattr(e2b_module, "Sandbox", FakeSandbox, raising=False)
    monkeypatch.setattr(e2b_module, "_VNCServer", FakeStream, raising=False)

    url = e2b_module.get_stream_url("sandbox-1")

    assert url == "https://stream.example/?password=secret-key"
    assert FakeStream.instances[0].started_with is True


def test_pause_and_kill_use_class_lifecycle_api(monkeypatch):
    monkeypatch.setattr(e2b_module, "Sandbox", FakeSandbox, raising=False)

    assert e2b_module.pause_sandbox("sandbox-1") is True
    assert e2b_module.kill_sandbox("sandbox-1") is True
    assert FakeSandbox.paused == ("sandbox-1", True, "test-e2b-key")
    assert FakeSandbox.killed == ("sandbox-1", "test-e2b-key")
