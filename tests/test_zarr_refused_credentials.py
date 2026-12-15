"""The store reader over real HTTP: what counts as refused credentials (#789).

``_load_grid_from_zarr`` reports ``PermissionError`` when the server
answers 401, and only then. These tests use a local server and no mock,
because the fault was in how a real library's error was read: its text
repeats the address, and the old rule looked for the digits there.
"""

from __future__ import annotations

import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from datafactory_query.backends_zarr import _load_grid_from_zarr


class _AlwaysAnswers(BaseHTTPRequestHandler):
    """Answers every request with one status and no body."""

    status = 401

    def log_message(self, *args: object) -> None:
        pass

    def _answer(self) -> None:
        self.send_response(self.status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = do_HEAD = _answer  # noqa: N815


@pytest.fixture
def server() -> Iterator[tuple[type[_AlwaysAnswers], str]]:
    handler = type("Handler", (_AlwaysAnswers,), {})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield handler, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_a_401_from_the_server_is_refused_credentials(server) -> None:
    handler, base = server
    handler.status = 401
    with pytest.raises(PermissionError, match="Check ~/.netrc credentials"):
        _load_grid_from_zarr(f"{base}/grid.zarr", storage_options={})


@pytest.mark.parametrize("status", [403, 500, 503])
def test_another_status_under_a_path_holding_401_is_not(
    server, status: int,
) -> None:
    handler, base = server
    handler.status = status
    with pytest.raises(Exception) as caught:  # noqa: PT011
        _load_grid_from_zarr(f"{base}/v401/grid.zarr", storage_options={})
    assert not isinstance(caught.value, PermissionError), caught.value


def test_another_store_tried_while_handling_a_refusal_is_judged_alone(
    server,
) -> None:
    """A caller falls back to a mirror when the first store refuses it. The
    mirror's own failure is not a refusal, although the first store's 401
    is the error being handled when it is raised."""
    handler, base = server
    handler.status = 401
    with pytest.raises(Exception) as caught:  # noqa: PT011
        try:
            _load_grid_from_zarr(f"{base}/grid.zarr", storage_options={})
        except PermissionError:
            handler.status = 500
            _load_grid_from_zarr(f"{base}/mirror.zarr", storage_options={})
    assert not isinstance(caught.value, PermissionError), caught.value
    assert getattr(caught.value, "status", None) == 500


# The next two already held before #789: zarr turns a 404 and a refused
# connection into "group not found", which never went through the text
# rule. They are here so that the whole behaviour at such an address is
# written in one place.
def test_a_missing_store_under_a_path_holding_401_is_a_missing_store(
    server,
) -> None:
    handler, base = server
    handler.status = 404
    with pytest.raises(FileNotFoundError, match="not found or invalid"):
        _load_grid_from_zarr(f"{base}/v401/grid.zarr", storage_options={})


def test_nothing_listening_under_a_path_holding_401_is_a_missing_store() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with pytest.raises(FileNotFoundError, match="not found or invalid"):
        _load_grid_from_zarr(
            f"http://127.0.0.1:{port}/v401/grid.zarr", storage_options={},
        )
