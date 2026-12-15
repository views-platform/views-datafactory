"""The reader's country output from end to end, on a small store written
in the test: ``load_dataset`` and the fetch of the served event counts over
HTTP with credentials (ADR-058, #785). Each test fails when the line it
names is weakened; they close the gaps an independent mutation audit found.
"""

from __future__ import annotations

import base64
import json
import threading
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from datafactory_query import event_counts
from datafactory_query.dataset import load_dataset
from datafactory_query.event_counts import (
    ServedCounts,
    served_event_counts,
    with_event_counts,
)

IDENTITY = {
    "contract_version": "1.2.0",
    "build_commit": "abc123",
    "source_digest": "8c0c614735edbcc7",
}
TABLE = (
    "month_id,country_id,ged_sb_best,acled_count\n"
    "481,1,7.0,3.0\n481,2,5.0,0.0\n482,1,0.0,1.0\n482,2,2.0,4.0\n"
)


def _tiny_store(path: Path, **attrs: object) -> Path:
    """Two months, 2x2 cells: cells 1-3 labelled country 1, cell 4 country 2.
    By label country 1 has 12 deaths in January; counted from events it has 7."""
    time = np.array(["2020-01", "2020-02"], dtype="datetime64[ns]")
    code = np.array([[1, 1], [1, 2]], dtype=np.float32)
    deaths = np.array([[[4, 4], [4, 0]], [[0, 0], [0, 2]]], dtype=np.float32)
    acled = np.array([[[1, 1], [1, 0]], [[1, 0], [0, 4]]], dtype=np.float32)
    ds = xr.Dataset(
        {
            "ged_sb_best": (("time", "lat", "lon"), deaths),
            "acled_count": (("time", "lat", "lon"), acled),
            "gaul0_code": (("time", "lat", "lon"), np.stack([code, code])),
            "pgid": (("lat", "lon"), np.array([[1, 2], [3, 4]])),
        },
        coords={"time": time, "lat": [0.25, 0.75], "lon": [0.25, 0.75]},
        attrs={
            **IDENTITY,
            "feature_order": ["ged_sb_best", "acled_count", "gaul0_code"],
            "feature_agg_types": ["extensive", "extensive", "static"],
            "source_features": {"acled_features": ["acled_count"]},
            "first_valid_month_ids": {},
            "last_valid_month_id": 482,
            **attrs,
        },
    )
    ds.to_zarr(path, consolidated=True)
    return path


def _reference(path: Path, table: str = TABLE, **index: object) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "index.json").write_text(
        json.dumps(
            {
                **IDENTITY,
                "event_columns": {"columns": ["ged_sb_best", "acled_count"]},
                **index,
            }
        )
    )
    (path / "country_month.csv").write_text(table)
    return path


@pytest.fixture
def store(tmp_path: Path) -> Path:
    _reference(tmp_path / "reference")
    return _tiny_store(tmp_path / "grid.zarr")


class _Handler(BaseHTTPRequestHandler):
    root: Path
    need: str | None = None
    #: Path -> status the next requests for it get, one per request.
    fail: dict
    seen: list

    def log_message(self, *a: object) -> None:
        pass

    def _go(self) -> None:
        type(self).seen.append(
            (self.command, self.path, self.headers.get("Authorization"))
        )
        if self.need and self.headers.get("Authorization") != self.need:
            self.send_response(401)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.fail.get(self.path):
            self.send_response(self.fail[self.path].pop(0))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        f = self.root / self.path.lstrip("/")
        if not f.is_file():
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(body)

    do_GET = do_HEAD = _go  # noqa: N815


@pytest.fixture
def served_over_http(tmp_path: Path):
    """A store's .zmetadata and its reference set behind a local HTTP server."""
    (tmp_path / "grid.zarr").mkdir()
    (tmp_path / "grid.zarr" / ".zmetadata").write_text(
        json.dumps({"metadata": {".zattrs": IDENTITY}})
    )
    _reference(tmp_path / "reference")
    handler = type(
        "H", (_Handler,), {"root": tmp_path, "need": None, "seen": [], "fail": {}}
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield handler, f"127.0.0.1:{server.server_address[1]}"
    server.shutdown()


# ---- R3, R4, R11: the caller's storage_options reach every file read
def test_the_callers_storage_options_reach_the_store_identity_and_the_reference_files(
    served_over_http,
):
    handler, host = served_over_http
    handler.need = "Bearer tok"
    options = {"client_kwargs": {"headers": {"Authorization": "Bearer tok"}}}
    served = served_event_counts(f"http://{host}/grid.zarr", None, options)
    assert served is not None
    assert all(auth == "Bearer tok" for _, _, auth in handler.seen)
    assert {p for _, p, _ in handler.seen} == {
        "/grid.zarr/.zmetadata",
        "/reference/index.json",
        "/reference/country_month.csv",
    }


# ---- R2: without storage_options, netrc credentials are resolved for the
# reference files too
def test_netrc_credentials_are_used_for_the_reference_files(
    served_over_http, tmp_path, monkeypatch
):
    handler, host = served_over_http
    home = tmp_path / "home"
    home.mkdir()
    (home / ".netrc").write_text("machine 127.0.0.1 login u password s3cret\n")
    (home / ".netrc").chmod(0o600)
    monkeypatch.setenv("HOME", str(home))
    handler.need = "Basic " + base64.b64encode(b"u:s3cret").decode()
    assert served_event_counts(f"http://{host}/grid.zarr") is not None


# ---- R5: the message masks credentials in the URL
def test_the_refusal_does_not_show_credentials_in_the_url(served_over_http, tmp_path):
    handler, host = served_over_http
    (tmp_path / "reference" / "index.json").unlink()
    # Built here, so the line that calls the reader does not hold the
    # password itself: a traceback prints that line.
    url = "http://u:" + "s3" + f"cret@{host}/grid.zarr"
    with pytest.raises(FileNotFoundError) as caught:
        served_event_counts(url, None, {})
    assert "s3cret" not in str(caught.value)
    # nor anywhere in the traceback a consumer's log would hold: the remote
    # library's own message repeats the URL, so it is not chained
    import traceback

    printed = "".join(traceback.format_exception(caught.value))
    assert "s3cret" not in printed
    assert "***:***@" in str(caught.value)
    assert caught.value.__cause__ is None


# A server error on the store's own metadata is not "an older store". The
# remote library reports every HTTP status as a missing file; a reader that
# read that as "no contract version" returned label sums for a new store.
@pytest.mark.parametrize("status", [403, 429, 500, 503])
def test_a_server_error_on_the_stores_metadata_is_refused(
    served_over_http, status: int
) -> None:
    handler, host = served_over_http
    handler.fail["/grid.zarr/.zmetadata"] = [status] * 4
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(FileNotFoundError, match="the store's metadata"):
            served_event_counts(f"http://{host}/grid.zarr", None, {})


def test_a_missing_file_under_a_url_that_holds_the_digits_401(
    served_over_http,
) -> None:
    # A port such as 40193, or a path such as /v401/: the digits are in
    # the message of every error from that server. A missing reference
    # set there is still a missing file, not refused credentials.
    handler, host = served_over_http
    with pytest.raises(FileNotFoundError, match="pass reference_dir"):
        served_event_counts(
            f"http://{host}/grid.zarr", f"http://{host}/v401/reference", {}
        )


def test_refused_credentials_are_a_permission_error(served_over_http) -> None:
    handler, host = served_over_http
    handler.need = "Basic never"
    with pytest.raises(PermissionError, match="Check ~/.netrc credentials"):
        served_event_counts(f"http://{host}/grid.zarr", None, {})


def test_refused_credentials_on_the_reference_set_alone(served_over_http) -> None:
    handler, host = served_over_http
    handler.fail["/reference/index.json"] = [401] * 4
    with pytest.raises(PermissionError, match=r"reference/index\.json"):
        served_event_counts(f"http://{host}/grid.zarr", None, {})


# ---- R8: an index that is not JSON is the same refusal
def test_an_index_that_is_not_json_is_refused(tmp_path):
    (tmp_path / "grid.zarr").mkdir()
    (tmp_path / "grid.zarr" / ".zmetadata").write_text(
        json.dumps({"metadata": {".zattrs": IDENTITY}})
    )
    (_reference(tmp_path / "reference") / "index.json").write_text(
        "<html>log in</html>"
    )
    with pytest.raises(ValueError, match="is not a reference index"):
        served_event_counts(tmp_path / "grid.zarr")


# ---- W10, W8, W24, W25: the key and the message
def _frame(rows, values):
    return pd.DataFrame(
        {"ged_sb_best": np.array(values, dtype=np.float32)},
        index=pd.MultiIndex.from_tuples(rows, names=["month_id", "country_id"]),
    )


def _served(months, countries, values):
    return ServedCounts(
        np.array(months, dtype=np.int64),
        np.array(countries, dtype=np.int64),
        {"ged_sb_best": np.array(values, dtype=np.float64)},
        "x",
    )


def test_a_country_above_every_served_code_is_not_matched_to_another_month():
    # W10: a lookup by one number per row would give (481, 12) and (482, 1)
    # the same key when the span comes from the served codes only (11).
    with pytest.raises(ValueError, match="first: month 481, country 12"):
        with_event_counts(
            _frame([(481, 12)], [0]), _served([481, 482], [9, 1], [1, 44]), 1980
        )


def test_a_served_row_for_code_minus_one_does_not_shadow_the_highest_country():
    # W8: with span = highest code + 1, (482, -1) and (481, 2) share a key.
    out = with_event_counts(
        _frame([(481, 2)], [0]), _served([482, 481], [-1, 2], [60, 5]), 1980
    )
    assert out["ged_sb_best"].tolist() == [5]


def test_the_refusal_names_the_first_missing_row_by_its_views_month():
    # W24: the missing row is the second. W25: the frame is on epoch 0, and
    # the message gives the VIEWS month.
    shift = 1980 * 12
    with pytest.raises(
        ValueError, match=r"1 \(month, country\) row\(s\).*first: month 482, country 3"
    ):
        with_event_counts(
            _frame([(481 + shift, 1), (482 + shift, 3)], [0, 0]),
            _served([481, 482], [1, 1], [7, 0]),
            0,
        )


# ---- W23: every requested event column is replaced
def test_every_event_column_is_replaced(tmp_path):
    frame = _frame([(481, 1)], [12]).assign(acled_count=np.float32(9))
    served = ServedCounts(
        np.array([481]),
        np.array([1]),
        {"ged_sb_best": np.array([7.0]), "acled_count": np.array([3.0])},
        "x",
    )
    out = with_event_counts(frame, served, 1980)
    assert out.iloc[0].tolist() == [7, 3]


# ---- load_dataset wiring
def test_load_dataset_end_to_end_on_a_small_store(store):
    out = load_dataset(
        region="global", output_format="country_month", data_dir=str(store)
    )
    assert out["ged_sb_best"].tolist() == [7, 5, 0, 2]
    assert out["acled_count"].tolist() == [3, 0, 1, 4]


def test_load_dataset_on_another_epoch(store):
    # D5: month ids on epoch 0 must still find their served rows.
    out = load_dataset(
        region="global",
        output_format="country_month",
        data_dir=str(store),
        month_id_epoch=0,
    )
    assert (
        out.index.get_level_values("month_id").tolist()
        == [2020 * 12 + 1] * 2 + [2020 * 12 + 2] * 2
    )
    assert out["ged_sb_best"].tolist() == [7, 5, 0, 2]


def test_load_dataset_hands_the_fetch_its_reference_dir_and_storage_options(
    store, monkeypatch
):
    # D2, D3
    seen = {}
    real = event_counts.served_event_counts

    def spy(data_dir, reference_dir=None, storage_options=None):
        seen.update(
            data_dir=data_dir,
            reference_dir=reference_dir,
            storage_options=storage_options,
        )
        return real(data_dir, reference_dir, None)

    monkeypatch.setattr(event_counts, "served_event_counts", spy)
    options = {"anything": 1}
    load_dataset(
        region="global",
        output_format="country_month",
        data_dir=str(store),
        reference_dir=store.parent / "reference",
        storage_options=options,
    )
    assert seen == {
        "data_dir": str(store),
        "reference_dir": store.parent / "reference",
        "storage_options": options,
    }


def test_the_refusal_comes_before_the_grid_is_read(tmp_path, monkeypatch):
    # D7: no reference set beside the store; the grid must not be loaded first.
    import datafactory_query.dataset as dataset

    grid = _tiny_store(tmp_path / "grid.zarr")
    monkeypatch.setattr(
        dataset, "_load_grid", lambda *a, **k: pytest.fail("the grid was read first")
    )
    with pytest.raises(FileNotFoundError, match="pass reference_dir"):
        load_dataset(region="global", output_format="country_month", data_dir=str(grid))


@pytest.mark.parametrize("fmt", ["feature_frame", "dataframe"])
def test_the_cell_formats_never_touch_the_reference_set(tmp_path, monkeypatch, fmt):
    # D6: a 1.2.0 store with no reference set still gives its cells.
    grid = _tiny_store(tmp_path / "grid.zarr")
    monkeypatch.setattr(
        event_counts, "served_event_counts", lambda *a, **k: pytest.fail("fetched")
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        load_dataset(region="global", output_format=fmt, data_dir=str(grid))


def test_the_old_store_warning_points_at_the_caller_of_load_dataset(tmp_path):
    # T6
    grid = _tiny_store(tmp_path / "grid.zarr", contract_version="1.1.0")
    with pytest.warns(UserWarning, match="sums over grid cells") as caught:
        load_dataset(region="global", output_format="country_month", data_dir=str(grid))
    assert [w.filename for w in caught if "sums over grid cells" in str(w.message)] == [
        __file__
    ]


# ---- The behaviour the review reports as a defect: these FAIL on the branch as it is.
@pytest.mark.parametrize("version", ["1.2", "1.2.0rc1", "v1.2.0", "1.3.0-beta"])
def test_a_version_that_is_not_plainly_older_is_not_treated_as_old(tmp_path, version):
    (tmp_path / "grid.zarr").mkdir()
    (tmp_path / "grid.zarr" / ".zmetadata").write_text(
        json.dumps({"metadata": {".zattrs": {**IDENTITY, "contract_version": version}}})
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises((FileNotFoundError, ValueError)):
            served_event_counts(tmp_path / "grid.zarr")


def test_a_store_whose_identity_cannot_be_read_is_not_treated_as_old(tmp_path):
    grid = _tiny_store(tmp_path / "grid.zarr")
    _reference(tmp_path / "reference")
    (grid / ".zmetadata").write_text("<html>temporarily unavailable</html>")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises((FileNotFoundError, ValueError, OSError)):
            served_event_counts(grid)


def test_a_new_store_without_a_build_commit_is_not_treated_as_old(tmp_path):
    (tmp_path / "grid.zarr").mkdir()
    (tmp_path / "grid.zarr" / ".zmetadata").write_text(
        json.dumps(
            {
                "metadata": {
                    ".zattrs": {"contract_version": "1.2.0", "build_commit": None}
                }
            }
        )
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises((FileNotFoundError, ValueError)):
            served_event_counts(tmp_path / "grid.zarr")
