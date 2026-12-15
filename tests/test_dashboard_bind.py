"""The dashboard has no login, so it must never listen wider than asked."""

from __future__ import annotations

import re
import socket
from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner

from stan import cli

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def served(monkeypatch):
    """Capture the addresses the dashboard would listen on."""
    got: list[str] = []
    monkeypatch.setenv("STAN_DASHBOARD_EXTRA_ORIGINS", "")
    monkeypatch.setattr(cli, "_resolve_dashboard_backend", lambda backend: None)
    monkeypatch.setattr(uvicorn, "run", lambda app, host, **kw: got.append(host))
    monkeypatch.setattr(cli, "_dashboard_sockets", lambda hosts, port: got.extend(hosts) or [])
    monkeypatch.setattr(uvicorn.Server, "run", lambda self, sockets=None: None)
    return got


TAILNET = {"hostname": "box", "suffix": "example.ts.net", "ip": "100.64.1.23"}


@pytest.mark.parametrize("tailscale,args,expected", [
    (None, [], ["127.0.0.1"]),
    (TAILNET, [], ["127.0.0.1", "100.64.1.23"]),
    (TAILNET, ["--host", "127.0.0.1"], ["127.0.0.1"]),
    (TAILNET, ["--host", "0.0.0.0"], ["0.0.0.0"]),
    (None, ["--host", "0.0.0.0"], ["0.0.0.0"]),
])
def test_listens_only_where_asked(monkeypatch, served, tailscale, args, expected):
    monkeypatch.setattr(cli, "_detect_tailscale", lambda: tailscale)
    result = CliRunner().invoke(cli.app, ["dashboard", *args])
    assert result.exit_code == 0, result.output
    assert served == expected


def test_sockets_bind_and_skip_unavailable_extra():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    # 192.0.2.1 (TEST-NET) is never a local address.
    socks = cli._dashboard_sockets(["127.0.0.1", "192.0.2.1"], port)
    try:
        assert [s.getsockname() for s in socks] == [("127.0.0.1", port)]
    finally:
        for s in socks:
            s.close()


def test_internal_helper_is_not_a_command():
    assert "resolve-dashboard" not in CliRunner().invoke(cli.app, ["--help"]).output


def test_readme_prompt_matches_agent_guide():
    """The copy-paste prompt lives in two files; they must not drift."""
    def prompt(name: str) -> str:
        return re.search(r"```text\n.*?```", (ROOT / name).read_text(encoding="utf-8"), re.S).group(0)
    assert prompt("README.md") == prompt("INSTALL_FOR_AGENTS.md")
