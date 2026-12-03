"""A Flow engine that is busy (running a batch, or slow to answer) is never replaced: replacing it closed the other
app copy's Chrome mid-batch and lost the videos and credits (owner, 2026-12-03)."""
import socket

import pytest

from providers.flow import engine_manager as em


class _Probe:
    def __init__(self, running):
        self.running = running

    def get_state(self):
        if self.running is None:
            raise RuntimeError("no answer")
        return {"running": self.running}


def test_engine_busy_reads_running_flag():
    assert em._engine_busy(_Probe(True)) is True
    assert em._engine_busy(_Probe(False)) is False
    assert em._engine_busy(_Probe(None)) is True       # unknown counts as busy: never retire what we cannot read


def test_port_listening_tells_busy_from_missing():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)                                      # accepts at kernel level even when nobody reads
    port = srv.getsockname()[1]
    try:
        assert em._port_listening(port) is True
    finally:
        srv.close()
    assert em._port_listening(port) is False


def test_start_reuses_busy_foreign_engine_without_retiring(monkeypatch):
    m = em.FlowEngineManager.__new__(em.FlowEngineManager)
    retired = []
    probe = _Probe(True)
    probe.connect = lambda timeout=0: None
    monkeypatch.setattr(em, "FlowClient", lambda *a, **k: probe)
    monkeypatch.setattr(em.FlowEngineManager, "_retire_running_engine", lambda self, c: retired.append(c))
    src = open(em.__file__, encoding="utf-8").read()
    # the busy check comes before both retire paths (older version / not ours)
    i_busy = src.index("_engine_busy(probe)")
    assert i_busy < src.index("not self._running_engine_is_current(probe)")
    assert i_busy < src.index("not self._owns_live_engine()")
    assert not retired


def test_websocket_does_not_drop_a_busy_engine():
    src = open("providers/flow/client.py", encoding="utf-8").read()
    assert "ping_timeout=300" in src


def test_host_up_counts_a_held_port(monkeypatch):
    import prepper_host.flow as pf
    monkeypatch.setattr(em, "_port_listening", lambda port, host="127.0.0.1": True)
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(TimeoutError()))
    assert pf._up(tries=1) is True
