"""Tests for spatial distribution (ADR-049).

Green / Beige / Red test taxonomy (ADR-005).
"""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from datafactory_viewpoint.spatial_distribution import (
    _distribute_value,
    get_spatial_distribution,
    passthrough,
    proportional,
)
from datafactory_viewpoint.spatial_weights import (
    SpatialWeightMap,
    build_spatial_weight_map,
)
from datafactory_viewpoint.viewpoint_config import ViewpointConfig

# ---- Helpers ----


def _write_gaul_parquet(
    path: Path,
    mapping: dict[int, int],
) -> Path:
    """Write a synthetic GAUL crosswalk parquet (gid, value)."""
    gids = list(mapping.keys())
    values = list(mapping.values())
    table = pa.table({
        "gid": pa.array(gids, type=pa.int32()),
        "value": pa.array(values, type=pa.int32()),
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path)
    return path


def _make_event(
    *,
    event_id: int = 1,
    where_prec: int = 5,
    priogrid_gid: int = 100,
    best: int = 100,
    low: int = 50,
    high: int = 150,
    unit: tuple[int, int] = (1, 10),
) -> dict:
    """Minimal event dict for spatial distribution tests.

    ``unit`` is the (country, admin-1) pair the event's own coordinates
    lie in (ADR-058). The default is the unit of ``_simple_weight_map``.
    """
    return {
        "id": event_id,
        "where_prec": where_prec,
        "priogrid_gid": priogrid_gid,
        "unit_gaul0_code": unit[0],
        "unit_gaul1_code": unit[1],
        "best": best,
        "low": low,
        "high": high,
        "date_start": "2023-06-15",
        "date_end": "2023-06-15",
        "date_prec": 1,
        "type_of_violence": 1,
        "_source_type": "annual",
        "_source_version": "25.1",
    }


def _events(
    columns: dict, *, gaul0: dict[int, int], gaul1: dict[int, int],
    units: list[tuple[int, int]] | None = None,
) -> pa.Table:
    """An event table carrying each event's own unit (ADR-058).

    By default an event's own unit is the one that labels its cell, read
    from the same two mappings the test writes as crosswalks. ``units``
    gives each event another (country, admin-1) pair.
    """
    if units is None:
        units = [
            (gaul0.get(pgid, -1), gaul1.get(pgid, -1))
            for pgid in columns["priogrid_gid"]
        ]
    return pa.table({
        **columns,
        "unit_gaul0_code": pa.array([u[0] for u in units], type=pa.int32()),
        "unit_gaul1_code": pa.array([u[1] for u in units], type=pa.int32()),
    })


def _simple_weight_map() -> SpatialWeightMap:
    """Weight map: admin-1 polygon 10 has 3 cells (50/30/20)."""
    return SpatialWeightMap(
        admin1_weights={
            10: {100: 0.5, 101: 0.3, 102: 0.2},
        },
        country_weights={
            1: {100: 0.5, 101: 0.3, 102: 0.2},
        },
        country_cell_admin1={1: {100: 10, 101: 10, 102: 10}},
        pgid_to_gaul1={100: 10, 101: 10, 102: 10},
        pgid_to_gaul0={100: 1, 101: 1, 102: 1},
        admin1_all_cells={10: [100, 101, 102]},
        country_all_cells={1: [100, 101, 102]},
    )


# ---- Green: _distribute_value ----


class TestDistributeValueGreen:

    def test_exact_split(self) -> None:
        """100 deaths across 50/30/20 = 50+30+20."""
        result = _distribute_value(
            100, {1: 0.5, 2: 0.3, 3: 0.2}
        )
        assert result == {1: 50, 2: 30, 3: 20}
        assert sum(result.values()) == 100

    def test_remainder_to_largest_fractional_remainder(self) -> None:
        """7 across 50/30/20: floors 3+2+1=6, remainder 1 to pgid 1.

        Renamed 2026-11-05. This was ``test_remainder_to_highest_weight``,
        which described the old mechanism -- but the assertion never
        distinguished the two rules, because here the highest weight (0.5)
        and the largest fractional remainder (0.5) are the same cell. They
        usually are, since weight and remainder correlate, which is why
        swapping the rule left this file green.
        See ``test_remainder_does_not_exceed_a_cell_ceiling`` for a case
        that does separate them.
        """
        result = _distribute_value(
            7, {1: 0.5, 2: 0.3, 3: 0.2}
        )
        assert sum(result.values()) == 7
        assert result[1] == 4
        assert result[2] == 2
        assert result[3] == 1

    def test_remainder_does_not_exceed_a_cell_ceiling(self) -> None:
        """The case that separates largest-remainder from highest-weight.

        10 across 50/25/25: ideal shares are exactly 5.0, 2.5, 2.5. The
        old rule handed the surplus to the highest-weighted cell, giving
        ``(6, 2, 2)`` -- a full unit above cell 1's ceiling of 5. Largest
        remainder gives it to one of the tied 0.5 remainders instead.

        This matters beyond rounding hygiene: sending the surplus to the
        largest cell every time is the concentration bias ADR-049 lists
        among its own negative consequences.
        """
        result = _distribute_value(
            10, {1: 0.5, 2: 0.25, 3: 0.25}
        )
        assert sum(result.values()) == 10
        assert result[1] == 5, (
            "cell 1's ideal share is exactly 5.0; 6 is the weight-ranked "
            "defect replaced on 2026-11-05"
        )
        assert result[2] == 3
        assert result[3] == 2

    def test_conservation_prime(self) -> None:
        """Prime number (13) conserved exactly."""
        result = _distribute_value(
            13, {10: 0.5, 20: 0.3, 30: 0.2}
        )
        assert sum(result.values()) == 13

    def test_zero_value(self) -> None:
        """Zero deaths distributed as all zeros."""
        result = _distribute_value(
            0, {1: 0.5, 2: 0.3, 3: 0.2}
        )
        assert result == {1: 0, 2: 0, 3: 0}

    def test_one_death_one_cell(self) -> None:
        """Single death goes to the single cell."""
        result = _distribute_value(1, {5: 1.0})
        assert result == {5: 1}

    def test_tie_break_lowest_pgid(self) -> None:
        """Equal weights: remainder goes to lowest pgid."""
        result = _distribute_value(
            1, {200: 0.5, 100: 0.5}
        )
        assert sum(result.values()) == 1
        assert result[100] == 1
        assert result[200] == 0

    def test_empty_weights(self) -> None:
        """Empty weights returns empty dict."""
        assert _distribute_value(10, {}) == {}


# ---- Green: proportional strategy ----


class TestProportionalGreen:

    def test_well_located_passthrough(self) -> None:
        """where_prec <= 3 passes through unchanged."""
        event = _make_event(where_prec=2, best=10)
        result = proportional(event, _simple_weight_map())
        assert result == [event]

    def test_where_prec_4_uses_admin1(self) -> None:
        """where_prec=4 distributes across admin-1 polygon."""
        event = _make_event(
            where_prec=4, priogrid_gid=100, best=100,
        )
        wm = _simple_weight_map()
        result = proportional(event, wm)
        assert len(result) == 3
        total_best = sum(r["best"] for r in result)
        assert total_best == 100
        pgids = [r["priogrid_gid"] for r in result]
        assert sorted(pgids) == [100, 101, 102]

    def test_where_prec_5_uses_admin1(self) -> None:
        """where_prec=5 also uses admin-1."""
        event = _make_event(
            where_prec=5, priogrid_gid=100, best=10,
        )
        result = proportional(event, _simple_weight_map())
        assert len(result) == 3
        assert sum(r["best"] for r in result) == 10

    def test_where_prec_6_uses_country(self) -> None:
        """where_prec=6 uses country polygon."""
        event = _make_event(
            where_prec=6, priogrid_gid=100, best=100,
        )
        result = proportional(event, _simple_weight_map())
        assert len(result) == 3
        assert sum(r["best"] for r in result) == 100

    def test_where_prec_7_uses_country(self) -> None:
        """where_prec=7 (international) also uses country."""
        event = _make_event(
            where_prec=7, priogrid_gid=100, best=50,
        )
        result = proportional(event, _simple_weight_map())
        assert len(result) == 3
        assert sum(r["best"] for r in result) == 50

    def test_each_cell_receives_its_weighted_share_not_an_equal_one(
        self,
    ) -> None:
        """Magnitudes per cell, not just the total and the cell set.

        Added 2026-11-12, the second half of the gap the mutation audit
        found. Every other test in this class asserts the sum over the
        allocated rows and the set of cells they land on. Both are
        invariant to the weights: an allocation that ignored
        ``weights`` and spread 100 deaths equally over the same three
        cells gives 34/33/33 -- three cells, total 100 -- and passes
        all of them.

        ``_simple_weight_map`` is 50/30/20 and 100 deaths divide into it
        exactly, so the expected values are arithmetic rather than
        rounding-dependent. ``TestDistributeValueGreen`` already pins
        the apportionment of a given weight dict; this pins that
        ``proportional`` applies the map's weights rather than some
        other distribution over the right cells.

        Two things this does **not** establish, both measured by the
        re-audit rather than reasoned about. It exercises no remainder,
        because all three fields divide exactly into these weights --
        so it cannot distinguish independent per-field apportionment
        from three copies of a lucky division; ``test_apportionment.py``
        covers that. And ``_simple_weight_map`` declares the same
        weights for the admin-1 and country polygons, so this cannot
        tell which of the two the strategy read; only
        ``test_provenance_annotations`` can, via
        ``_spatial_polygon_code``.
        """
        event = _make_event(
            where_prec=4, priogrid_gid=100, best=100, low=50, high=150,
        )
        result = proportional(event, _simple_weight_map())
        allocated = {r["priogrid_gid"]: r["best"] for r in result}
        assert allocated == {100: 50, 101: 30, 102: 20}, (
            f"expected the 50/30/20 weights to place 50/30/20 deaths, "
            f"got {allocated}. An equal spread over these same three "
            f"cells would be 34/33/33 and would conserve the total."
        )
        # low and high are apportioned by the same weights, independently.
        assert {r["priogrid_gid"]: r["low"] for r in result} == {
            100: 25, 101: 15, 102: 10,
        }
        assert {r["priogrid_gid"]: r["high"] for r in result} == {
            100: 75, 101: 45, 102: 30,
        }

    def test_conservation_all_fields(self) -> None:
        """best, low, high all conserved independently."""
        event = _make_event(
            where_prec=4, best=100, low=50, high=150,
        )
        result = proportional(event, _simple_weight_map())
        assert sum(r["best"] for r in result) == 100
        assert sum(r["low"] for r in result) == 50
        assert sum(r["high"] for r in result) == 150

    def test_provenance_annotations(self) -> None:
        """Distributed rows carry spatial provenance."""
        event = _make_event(where_prec=5, priogrid_gid=100)
        result = proportional(event, _simple_weight_map())
        for row in result:
            assert row["_spatial_distributed"] is True
            assert row["_spatial_source_pgid"] == 100
            assert row["_spatial_polygon_code"] == 10
            assert row["_spatial_n_cells"] == 3

    def test_sorted_output_by_pgid(self) -> None:
        """Output rows are sorted by pgid."""
        event = _make_event(where_prec=4)
        result = proportional(event, _simple_weight_map())
        pgids = [r["priogrid_gid"] for r in result]
        assert pgids == sorted(pgids)

    def test_original_fields_preserved(self) -> None:
        """Non-distributed fields carry through."""
        event = _make_event(where_prec=4)
        result = proportional(event, _simple_weight_map())
        for row in result:
            assert row["date_start"] == "2023-06-15"
            assert row["type_of_violence"] == 1
            assert row["id"] == 1


# ---- Green: passthrough strategy ----


class TestPassthroughGreen:

    def test_passthrough_returns_event_unchanged(self) -> None:
        event = _make_event(where_prec=5, best=100)
        result = passthrough(event, _simple_weight_map())
        assert result == [event]

    def test_passthrough_ignores_weight_map(self) -> None:
        event = _make_event(where_prec=6)
        result = passthrough(event, SpatialWeightMap())
        assert result == [event]


# ---- Green: get_spatial_distribution registry ----


class TestRegistryGreen:

    def test_lookup_proportional(self) -> None:
        fn = get_spatial_distribution("proportional")
        assert fn is proportional

    def test_lookup_passthrough(self) -> None:
        fn = get_spatial_distribution("passthrough")
        assert fn is passthrough


# ---- Green: build_spatial_weight_map ----


class TestWeightMapGreen:

    def test_each_weight_is_its_cell_share_of_polygon_deaths(
        self, tmp_path: Path,
    ) -> None:
        """The property ADR-049 exists for: shares, not a flat spread.

        Added 2026-11-12. The independent mutation audit of this epic
        replaced ``_compute_weights``'s ``deaths / total`` with a flat
        ``1.0 / n`` -- making every allocation uniform over the weighted
        cells -- and every guard the epic added stayed green. The four
        tests below assert that weights sum to one, that only
        well-located events contribute, which cells are present and
        which excluded. A flat spread satisfies all four.

        This is a *different* uniformity from the documented fallback
        for a polygon with no well-located deaths (see
        ``docs/CICs/SpatialWeightMap.md``, section 3 step 4). That one
        spreads over the polygon's whole cell list and so changes the
        cell set, which other guards do see. Replacing the weights
        changes only the magnitudes, which nothing saw until this test.
        """
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet",
            {10: 100, 11: 100, 12: 100, 13: 200},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet",
            {10: 1, 11: 1, 12: 1, 13: 1},
        )
        # Primes, chosen so that no share is exactly representable at
        # two decimal places, and no cell's share equals 1/n of either
        # polygon. The first property closes a survivor from the
        # re-audit of this test: the fixture was 60/30/10 of 100 and
        # 60/30/10/400 of 500, whose shares are all exact at 2dp, so
        # quantising every weight with round(share, 2) passed the
        # entire suite. Quantisation is not a hypothetical defect --
        # in a real GAUL polygon with many cells it rounds the small
        # ones to zero weight, and a polygon whose every cell rounds
        # to zero makes apportion raise. The second property is what
        # makes a uniform spread disagree on every cell.
        deaths = {10: 7, 11: 11, 12: 13, 13: 29}
        gaul1_of = {10: 100, 11: 100, 12: 100, 13: 200}
        table = _events({
            "where_prec": [1, 1, 1, 1],
            "priogrid_gid": list(deaths),
            "best": list(deaths.values()),
        }, gaul0=dict.fromkeys(deaths, 1), gaul1=gaul1_of)
        wm = build_spatial_weight_map(table, gaul1, gaul0)

        admin1_total = 7 + 11 + 13
        for pgid in (10, 11, 12):
            expected = deaths[pgid] / admin1_total
            actual = wm.admin1_weights[100][pgid]
            assert actual == pytest.approx(expected), (
                f"admin-1 cell {pgid} carries {deaths[pgid]} of "
                f"{admin1_total} well-located deaths, so its share must "
                f"be {expected:.6f}, not {actual:.6f}. A flat spread "
                f"over this polygon's 3 weighted cells gives 0.333333 "
                f"for each -- that is the mutation this test exists to "
                f"catch, and it conserves totals while doing it."
            )

        country_total = 7 + 11 + 13 + 29
        for pgid, n in deaths.items():
            expected = n / country_total
            actual = wm.country_weights[1][pgid]
            assert wm.country_cell_admin1[1][pgid] == gaul1_of[pgid]
            assert actual == pytest.approx(expected), (
                f"country cell {pgid} carries {n} of {country_total} "
                f"well-located deaths, so its share must be "
                f"{expected:.6f}, not {actual:.6f}"
            )

    def test_weights_sum_to_one(self, tmp_path: Path) -> None:
        """Weights within each polygon sum to 1.0."""
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet",
            {10: 100, 11: 100, 12: 200},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet",
            {10: 1, 11: 1, 12: 1},
        )
        table = _events({
            "where_prec": [1, 1, 1],
            "priogrid_gid": [10, 11, 12],
            "best": [60, 30, 10],
        }, gaul0={10: 1, 11: 1, 12: 1}, gaul1={10: 100, 11: 100, 12: 200})
        wm = build_spatial_weight_map(table, gaul1, gaul0)
        for weights in wm.admin1_weights.values():
            assert abs(sum(weights.values()) - 1.0) < 1e-9
        for weights in wm.country_weights.values():
            assert abs(sum(weights.values()) - 1.0) < 1e-9

    def test_well_located_only(self, tmp_path: Path) -> None:
        """Only where_prec <= 3 events contribute to weights."""
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet", {10: 100},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet", {10: 1},
        )
        table = _events({
            "where_prec": [1, 5],
            "priogrid_gid": [10, 10],
            "best": [50, 1000],
        }, gaul0={10: 1}, gaul1={10: 100})
        wm = build_spatial_weight_map(table, gaul1, gaul0)
        assert wm.admin1_weights[100][10] == 1.0

    def test_gaul_minus1_excluded(self, tmp_path: Path) -> None:
        """Cells with gaul_code=-1 excluded from crosswalk."""
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet", {10: -1, 11: 100},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet", {10: -1, 11: 1},
        )
        table = _events({
            "where_prec": [1, 1],
            "priogrid_gid": [10, 11],
            "best": [50, 50],
        }, gaul0={10: -1, 11: 1}, gaul1={10: -1, 11: 100})
        wm = build_spatial_weight_map(table, gaul1, gaul0)
        assert 10 not in wm.pgid_to_gaul1
        assert 11 in wm.pgid_to_gaul1

    def test_all_cells_populated(self, tmp_path: Path) -> None:
        """admin1_all_cells and country_all_cells populated."""
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet",
            {10: 100, 11: 100, 12: 200},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet",
            {10: 1, 11: 1, 12: 2},
        )
        table = _events({
            "where_prec": [1],
            "priogrid_gid": [10],
            "best": [10],
        }, gaul0={10: 1, 11: 1, 12: 2}, gaul1={10: 100, 11: 100, 12: 200})
        wm = build_spatial_weight_map(table, gaul1, gaul0)
        assert sorted(wm.admin1_all_cells[100]) == [10, 11]
        assert wm.admin1_all_cells[200] == [12]
        assert sorted(wm.country_all_cells[1]) == [10, 11]


class TestTheWeightsFollowTheEventsNotTheLabels:
    """ADR-058 clause 3, as amended: a unit's weights are where the
    precisely located deaths of its own events lie. The label of a cell
    decides nothing unless a unit has no such death."""

    def test_a_units_deaths_in_a_cell_labelled_with_a_neighbour_count_for_it(
        self, tmp_path: Path,
    ) -> None:
        """Unit 10 of country 1 labels cell 100 only. Most of its located
        deaths lie in cell 101, which is labelled with unit 20 of country
        2. The label rule would give cell 100 everything."""
        labels0 = {100: 1, 101: 2}
        labels1 = {100: 10, 101: 20}
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", labels1)
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", labels0)
        table = _events({
            "where_prec": [1, 1, 1],
            "priogrid_gid": [100, 101, 101],
            "best": [20, 60, 5],
        }, gaul0=labels0, gaul1=labels1,
            units=[(1, 10), (1, 10), (2, 20)])

        wm = build_spatial_weight_map(table, gaul1, gaul0)

        assert wm.admin1_weights[10] == pytest.approx({100: 0.25, 101: 0.75})
        assert wm.admin1_weights[20] == pytest.approx({101: 1.0})
        assert wm.country_weights[1] == pytest.approx({100: 0.25, 101: 0.75})
        assert wm.country_weights[2] == pytest.approx({101: 1.0})
        # cell 101 is labelled with unit 20; for country 1 it counts toward
        # country 1's own unit there
        assert wm.country_cell_admin1 == {1: {100: 10, 101: 10}, 2: {101: 20}}
        # and an event recorded to unit 10 as a whole follows them
        event = _make_event(where_prec=4, priogrid_gid=100, best=80, unit=(1, 10))
        assert {
            r["priogrid_gid"]: r["best"] for r in proportional(event, wm)
        } == {100: 20, 101: 60}

    def test_a_unit_that_labels_no_cell_still_has_weights(
        self, tmp_path: Path,
    ) -> None:
        """A province too small to win a cell. Its located deaths say
        where an event recorded to it as a whole belongs."""
        labels0 = {100: 1}
        labels1 = {100: 10}
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", labels1)
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", labels0)
        table = _events({
            "where_prec": [2], "priogrid_gid": [100], "best": [9],
        }, gaul0=labels0, gaul1=labels1, units=[(1, 77)])

        wm = build_spatial_weight_map(table, gaul1, gaul0)

        assert 77 not in wm.admin1_all_cells
        assert wm.admin1_weights[77] == {100: 1.0}

    def test_events_without_a_unit_give_no_weight(self, tmp_path: Path) -> None:
        labels0 = {100: 1}
        labels1 = {100: 10}
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", labels1)
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", labels0)
        table = _events({
            "where_prec": [1, 1], "priogrid_gid": [100, 100], "best": [5, 500],
        }, gaul0=labels0, gaul1=labels1, units=[(1, 10), (-1, -1)])

        wm = build_spatial_weight_map(table, gaul1, gaul0)

        assert wm.admin1_weights == {10: {100: 1.0}}
        assert wm.country_weights == {1: {100: 1.0}}
        assert wm.country_cell_admin1 == {1: {100: 10}}

    def test_a_cell_counts_toward_the_countrys_largest_unit_there(
        self, tmp_path: Path,
    ) -> None:
        """Cell 100 holds located deaths of three admin-1 units of
        country 1: 30, 50 and 50. The larger wins, and of two equal ones
        the lower code. The cell's share is all 130."""
        labels0 = {100: 1, 101: 1}
        labels1 = {100: 10, 101: 10}
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", labels1)
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", labels0)
        table = _events({
            "where_prec": [1, 1, 1, 1],
            "priogrid_gid": [100, 100, 100, 101],
            "best": [30, 50, 50, 70],
        }, gaul0=labels0, gaul1=labels1,
            units=[(1, 10), (1, 12), (1, 11), (1, 10)])

        wm = build_spatial_weight_map(table, gaul1, gaul0)

        assert wm.country_weights[1] == pytest.approx({100: 0.65, 101: 0.35})
        assert wm.country_cell_admin1[1] == {100: 11, 101: 10}

    @pytest.mark.parametrize(("where_prec", "counts"), [
        (1, True), (2, True), (3, True), (4, False), (5, False), (6, False),
    ])
    def test_only_events_located_to_a_district_or_better_give_weight(
        self, tmp_path: Path, where_prec: int, counts: bool,
    ) -> None:
        labels0 = {100: 1, 101: 1}
        labels1 = {100: 10, 101: 10}
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", labels1)
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", labels0)
        table = _events({
            "where_prec": [1, where_prec],
            "priogrid_gid": [100, 101],
            "best": [10, 30],
        }, gaul0=labels0, gaul1=labels1)

        wm = build_spatial_weight_map(table, gaul1, gaul0)

        want = {100: 0.25, 101: 0.75} if counts else {100: 1.0}
        assert wm.admin1_weights[10] == pytest.approx(want)

    def test_a_negative_admin1_code_gives_weight(self, tmp_path: Path) -> None:
        """The Azores supplement's admin-1 codes are negative. Only -1
        means no unit."""
        labels0 = {300: 325}
        labels1 = {300: -3728}
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", labels1)
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", labels0)
        table = _events({
            "where_prec": [1], "priogrid_gid": [300], "best": [4],
        }, gaul0=labels0, gaul1=labels1, units=[(325, -3728)])

        wm = build_spatial_weight_map(table, gaul1, gaul0)

        assert wm.admin1_weights == {-3728: {300: 1.0}}
        assert wm.country_cell_admin1 == {325: {300: -3728}}

    def test_a_unit_whose_located_events_have_no_deaths_has_no_weights(
        self, tmp_path: Path,
    ) -> None:
        """Zero deaths say nothing about where deaths are. The unit is
        absent, so an event recorded to it falls back to its labelled
        cells instead of failing on all-zero weights."""
        labels0 = {100: 1, 101: 1}
        labels1 = {100: 10, 101: 10}
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", labels1)
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", labels0)
        table = _events({
            "where_prec": [1], "priogrid_gid": [100], "best": [0],
        }, gaul0=labels0, gaul1=labels1)

        wm = build_spatial_weight_map(table, gaul1, gaul0)

        assert wm.admin1_weights == {}
        assert wm.country_weights == {}
        assert wm.country_cell_admin1 == {}
        event = _make_event(where_prec=4, priogrid_gid=100, best=10, unit=(1, 10))
        assert {
            r["priogrid_gid"]: r["best"] for r in proportional(event, wm)
        } == {100: 5, 101: 5}

    def test_a_table_without_the_unit_columns_is_refused(
        self, tmp_path: Path,
    ) -> None:
        gaul1 = _write_gaul_parquet(tmp_path / "gaul1.parquet", {100: 10})
        gaul0 = _write_gaul_parquet(tmp_path / "gaul0.parquet", {100: 1})
        table = pa.table({
            "where_prec": [1], "priogrid_gid": [100], "best": [5],
        })
        with pytest.raises(ValueError, match="unit_gaul0_code"):
            build_spatial_weight_map(table, gaul1, gaul0)


# ---- Green: ViewpointConfig spatial validation ----


class TestConfigGreen:

    def test_default_spatial_strategy(
        self, tmp_path: Path
    ) -> None:
        """Default config has proportional spatial strategy."""
        cfg = ViewpointConfig(
            consolidated_path=tmp_path / "store.parquet",
        )
        assert cfg.spatial_distribution_strategy == "proportional"

    def test_passthrough_spatial_strategy(
        self, tmp_path: Path
    ) -> None:
        cfg = ViewpointConfig(
            consolidated_path=tmp_path / "store.parquet",
            spatial_distribution_strategy="passthrough",
        )
        assert cfg.spatial_distribution_strategy == "passthrough"


# ---- Green: builder integration ----


class TestBuilderIntegrationGreen:

    def test_passthrough_no_spatial_expansion(
        self, tmp_path: Path
    ) -> None:
        """Passthrough strategy produces zero spatial expansion."""
        from conftest import make_ucdp_event, write_test_parquet

        from datafactory_viewpoint.builders.ucdp_v1 import (
            build_ucdp_v1,
        )

        events = [
            make_ucdp_event(
                event_id=1, where_prec=5, priogrid_gid=100,
            ),
        ]
        store = write_test_parquet(
            tmp_path / "store.parquet", events,
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            spatial_distribution_strategy="passthrough",
        )
        result = build_ucdp_v1(cfg)
        assert result.n_spatially_distributed == 0
        assert result.n_events_output == 1

    def test_proportional_with_gaul_crosswalks(
        self, tmp_path: Path
    ) -> None:
        """End-to-end: where_prec=5 event distributed with GAUL."""
        from conftest import (
            make_ucdp_event,
            write_event_units,
            write_test_parquet,
        )

        from datafactory_viewpoint.builders.ucdp_v1 import (
            build_ucdp_v1,
        )

        events = [
            make_ucdp_event(
                event_id=1, where_prec=1, priogrid_gid=10,
                best=60,
            ),
            make_ucdp_event(
                event_id=2, where_prec=1, priogrid_gid=11,
                best=40,
            ),
            make_ucdp_event(
                event_id=3, where_prec=5, priogrid_gid=10,
                best=100,
            ),
        ]
        store = write_test_parquet(
            tmp_path / "store.parquet", events,
        )
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet",
            {10: 100, 11: 100},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet",
            {10: 1, 11: 1},
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            spatial_distribution_strategy="proportional",
            gaul1_crosswalk_path=gaul1,
            gaul0_crosswalk_path=gaul0,
            event_units_path=write_event_units(
                tmp_path / "units.parquet", events, (1, 100),
            ),
        )
        result = build_ucdp_v1(cfg)
        assert result.n_spatially_distributed == 1
        output = pq.read_table(result.output_path)
        bests = output.column("best").to_pylist()
        assert sum(bests) == 60 + 40 + 100

    def test_spatial_distributed_bypasses_where_prec_filter(
        self, tmp_path: Path
    ) -> None:
        """Spatially distributed events bypass exclude_where_prec."""
        from conftest import (
            make_ucdp_event,
            write_event_units,
            write_test_parquet,
        )

        from datafactory_viewpoint.builders.ucdp_v1 import (
            build_ucdp_v1,
        )

        events = [
            make_ucdp_event(
                event_id=1, where_prec=1, priogrid_gid=10,
                best=50,
            ),
            make_ucdp_event(
                event_id=2, where_prec=5, priogrid_gid=10,
                best=30,
            ),
        ]
        store = write_test_parquet(
            tmp_path / "store.parquet", events,
        )
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet", {10: 100},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet", {10: 1},
        )
        cfg = ViewpointConfig(
            consolidated_path=store,
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            spatial_distribution_strategy="proportional",
            gaul1_crosswalk_path=gaul1,
            gaul0_crosswalk_path=gaul0,
            event_units_path=write_event_units(
                tmp_path / "units.parquet", events, (1, 100),
            ),
            exclude_where_prec=(5,),
        )
        result = build_ucdp_v1(cfg)
        assert result.n_events_output == 2
        output = pq.read_table(result.output_path)
        total = sum(output.column("best").to_pylist())
        assert total == 50 + 30


# ---- The event's own unit decides, not the label of its cell (ADR-058) ----


def _border_weight_map() -> SpatialWeightMap:
    """Two countries. Cell 200 is a border cell labelled with country 2.

    Country 1 (admin-1 units 10 and 11): cells 100, 101 (unit 10) and 102
    (unit 11). Country 2 (admin-1 unit 20): cells 200 and 201.
    """
    return SpatialWeightMap(
        admin1_weights={
            10: {100: 0.75, 101: 0.25},
            11: {102: 1.0},
            20: {200: 0.5, 201: 0.5},
        },
        country_weights={
            1: {100: 0.6, 101: 0.2, 102: 0.2},
            2: {200: 0.5, 201: 0.5},
        },
        country_cell_admin1={
            1: {100: 10, 101: 10, 102: 11},
            2: {200: 20, 201: 20},
        },
        pgid_to_gaul1={100: 10, 101: 10, 102: 11, 200: 20, 201: 20},
        pgid_to_gaul0={100: 1, 101: 1, 102: 1, 200: 2, 201: 2},
        admin1_all_cells={10: [100, 101], 11: [102], 20: [200, 201]},
        country_all_cells={1: [100, 101, 102], 2: [200, 201]},
    )


class TestTheEventsOwnUnitDecides:

    def test_a_country_event_in_a_cell_labelled_with_the_neighbour_stays_home(
        self,
    ) -> None:
        """The event's coordinates are in country 1. Its cell, 200, is
        labelled with country 2. It is spread over country 1's cells and
        none of country 2's. The label of the cell would send every death
        abroad."""
        event = _make_event(
            where_prec=6, priogrid_gid=200, best=100, low=50, high=150,
            unit=(1, 10),
        )
        rows = proportional(event, _border_weight_map())

        assert {r["priogrid_gid"]: r["best"] for r in rows} == {
            100: 60, 101: 20, 102: 20,
        }
        assert {r["unit_gaul0_code"] for r in rows} == {1}

    def test_an_admin1_event_in_a_cell_labelled_with_the_neighbour_stays_home(
        self,
    ) -> None:
        event = _make_event(
            where_prec=4, priogrid_gid=200, best=100, unit=(1, 10),
        )
        rows = proportional(event, _border_weight_map())

        assert {r["priogrid_gid"]: r["best"] for r in rows} == {100: 75, 101: 25}
        assert {(r["unit_gaul0_code"], r["unit_gaul1_code"]) for r in rows} == {
            (1, 10),
        }

    def test_each_share_of_a_country_event_counts_toward_the_admin1_unit_it_lands_in(
        self,
    ) -> None:
        """The event's own admin-1 unit is 10. Its share in cell 102
        counts toward unit 11, the unit that cell is in."""
        event = _make_event(
            where_prec=6, priogrid_gid=100, best=100, unit=(1, 10),
        )
        rows = proportional(event, _border_weight_map())

        assert {r["priogrid_gid"]: r["unit_gaul1_code"] for r in rows} == {
            100: 10, 101: 10, 102: 11,
        }

    def test_every_share_lies_in_the_events_country(self) -> None:
        wm = _border_weight_map()
        parent = {10: 1, 11: 1, 20: 2}
        for where_prec in (4, 5, 6, 7):
            event = _make_event(
                where_prec=where_prec, priogrid_gid=200, unit=(1, 10),
            )
            for row in proportional(event, wm):
                assert parent[row["unit_gaul1_code"]] == row["unit_gaul0_code"] == 1

    def test_the_total_is_conserved_when_the_unit_is_not_the_cells(self) -> None:
        event = _make_event(
            where_prec=6, priogrid_gid=200, best=101, low=7, high=1000,
            unit=(1, 10),
        )
        rows = proportional(event, _border_weight_map())
        assert sum(r["best"] for r in rows) == 101
        assert sum(r["low"] for r in rows) == 7
        assert sum(r["high"] for r in rows) == 1000

    def test_a_country_without_located_deaths_is_spread_over_its_labelled_cells(
        self,
    ) -> None:
        """The fallback. Each share counts toward the admin-1 unit that
        labels its cell, which lies in the event's country."""
        wm = SpatialWeightMap(
            pgid_to_gaul1={300: 30, 301: 31},
            pgid_to_gaul0={300: 3, 301: 3},
            admin1_all_cells={30: [300], 31: [301]},
            country_all_cells={3: [300, 301]},
        )
        event = _make_event(
            where_prec=6, priogrid_gid=300, best=10, unit=(3, 30),
        )
        rows = proportional(event, wm)
        assert [
            (r["priogrid_gid"], r["unit_gaul1_code"], r["best"]) for r in rows
        ] == [(300, 30, 5), (301, 31, 5)]

    def test_the_fallback_refuses_a_cell_without_an_admin1_label(self) -> None:
        wm = SpatialWeightMap(
            pgid_to_gaul1={300: 30},
            pgid_to_gaul0={300: 3, 301: 3},
            admin1_all_cells={30: [300]},
            country_all_cells={3: [300, 301]},
        )
        event = _make_event(where_prec=6, priogrid_gid=300, unit=(3, 30))
        with pytest.raises(ValueError, match="no admin-1 label"):
            proportional(event, wm)

    def test_a_cell_gets_one_share_of_a_country_event(self) -> None:
        """Two admin-1 units of the event's country have located deaths
        in cell 100. The cell still gets one share, so the event counts
        once there, and the share counts toward the unit named for the
        cell."""
        wm = SpatialWeightMap(
            country_weights={1: {100: 0.75, 101: 0.25}},
            country_cell_admin1={1: {100: 10, 101: 11}},
        )
        event = _make_event(where_prec=6, priogrid_gid=100, best=8, unit=(1, 10))
        rows = proportional(event, wm)
        assert [
            (r["priogrid_gid"], r["unit_gaul1_code"], r["best"]) for r in rows
        ] == [(100, 10, 6), (101, 11, 2)]

    def test_a_country_share_does_not_take_the_label_of_its_cell(self) -> None:
        """Country 1's located deaths lie in cell 200, which is labelled
        with country 2 and its unit 20. A share of a country-1 event
        landing there stays in country 1 and counts toward unit 11."""
        wm = SpatialWeightMap(
            country_weights={1: {100: 0.5, 200: 0.5}},
            country_cell_admin1={1: {100: 10, 200: 11}},
            pgid_to_gaul1={100: 10, 200: 20},
            pgid_to_gaul0={100: 1, 200: 2},
            admin1_all_cells={10: [100], 20: [200]},
            country_all_cells={1: [100], 2: [200]},
        )
        event = _make_event(where_prec=6, priogrid_gid=100, best=10, unit=(1, 10))
        rows = proportional(event, wm)
        assert [
            (r["priogrid_gid"], r["unit_gaul0_code"], r["unit_gaul1_code"], r["best"])
            for r in rows
        ] == [(100, 1, 10, 5), (200, 1, 11, 5)]

    def test_a_missing_cell_id_still_passes_through(self) -> None:
        event = _make_event(where_prec=6, priogrid_gid=0, unit=(1, 10))
        assert proportional(event, _border_weight_map()) == [event]

    def test_a_negative_admin1_code_is_a_unit(self) -> None:
        """The Azores supplement has negative admin-1 codes. Only -1
        means no unit."""
        wm = SpatialWeightMap(
            admin1_weights={-3728: {300: 1.0}},
            country_weights={325: {300: 1.0}},
            pgid_to_gaul1={300: -3728},
            pgid_to_gaul0={300: 325},
            admin1_all_cells={-3728: [300]},
            country_all_cells={325: [300]},
        )
        event = _make_event(
            where_prec=4, priogrid_gid=999, best=9, unit=(325, -3728),
        )
        rows = proportional(event, wm)
        assert [(r["priogrid_gid"], r["best"]) for r in rows] == [(300, 9)]


class TestTheBuilderSpreadsByTheEventsUnits:

    def test_every_event_lies_in_another_country_than_its_cell_is_labelled(
        self, tmp_path: Path,
    ) -> None:
        """Cells 100 and 101 are both labelled country 2, unit 20. Every
        event lies in country 1. The labels must not reach the output:
        not as the unit an event is spread over, not as the cells it may
        land in, not as the country or the admin-1 unit of a share."""
        from conftest import (
            make_ucdp_event,
            write_event_units,
            write_test_parquet,
        )

        from datafactory_viewpoint.builders.ucdp_v1 import build_ucdp_v1

        units = {1: (1, 10), 2: (1, 11), 3: (1, 11), 4: (1, 10), 5: (1, 10)}
        events = [
            make_ucdp_event(1, where_prec=1, priogrid_gid=100, best=30,
                            latitude=1.0, longitude=1.0),
            make_ucdp_event(2, where_prec=1, priogrid_gid=100, best=10,
                            latitude=1.1, longitude=1.0),
            make_ucdp_event(3, where_prec=1, priogrid_gid=101, best=60,
                            latitude=1.2, longitude=1.0),
            make_ucdp_event(4, where_prec=6, priogrid_gid=101, best=100,
                            low=100, high=100, latitude=1.3, longitude=1.0),
            make_ucdp_event(5, where_prec=4, priogrid_gid=101, best=7,
                            low=7, high=7, latitude=1.4, longitude=1.0),
        ]
        cfg = ViewpointConfig(
            consolidated_path=write_test_parquet(
                tmp_path / "store.parquet", events,
            ),
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            spatial_distribution_strategy="proportional",
            gaul0_crosswalk_path=_write_gaul_parquet(
                tmp_path / "gaul0.parquet", {100: 2, 101: 2},
            ),
            gaul1_crosswalk_path=_write_gaul_parquet(
                tmp_path / "gaul1.parquet", {100: 20, 101: 20},
            ),
            event_units_path=write_event_units(
                tmp_path / "units.parquet", events, lambda e: units[e["id"]],
            ),
        )

        build_ucdp_v1(cfg)

        rows = pq.read_table(cfg.output_path).to_pylist()
        spread = sorted(
            (r["id"], r["priogrid_gid"], r["unit_gaul0_code"],
             r["unit_gaul1_code"], r["best"])
            for r in rows if r["where_prec"] >= 4
        )
        assert spread == [
            # the country event: 40% and 60%, like country 1's located
            # deaths; cell 100 counts toward unit 10 (30 against 10)
            (4, 100, 1, 10, 40),
            (4, 101, 1, 11, 60),
            # the admin-1 event: unit 10's located deaths are all in 100
            (5, 100, 1, 10, 7),
        ]

    def test_spreading_needs_the_event_units_table(self, tmp_path: Path) -> None:
        from conftest import make_ucdp_event, write_test_parquet

        from datafactory_viewpoint.builders.ucdp_v1 import build_ucdp_v1

        events = [make_ucdp_event(1, where_prec=5, priogrid_gid=100)]
        cfg = ViewpointConfig(
            consolidated_path=write_test_parquet(
                tmp_path / "store.parquet", events,
            ),
            output_path=tmp_path / "vp" / "out.parquet",
            ledger_path=tmp_path / "prov" / "ledger.jsonl",
            spatial_distribution_strategy="proportional",
            gaul0_crosswalk_path=_write_gaul_parquet(
                tmp_path / "gaul0.parquet", {100: 1},
            ),
            gaul1_crosswalk_path=_write_gaul_parquet(
                tmp_path / "gaul1.parquet", {100: 10},
            ),
        )
        with pytest.raises(ValueError, match="unit_gaul0_code"):
            build_ucdp_v1(cfg)
        assert not cfg.output_path.exists()


# ---- Green: temporal + spatial composition ----


class TestCompositionGreen:

    def test_temporal_then_spatial(self) -> None:
        """Temporal first, then spatial; each conserves."""
        from datafactory_viewpoint.temporal_distribution import (
            get_distribution,
        )

        event = _make_event(
            where_prec=5, best=12, low=6, high=18,
        )
        event["date_prec"] = 5
        event["date_start"] = "2023-03-01"
        event["date_end"] = "2023-05-31"

        temporal_fn = get_distribution("ceil_split")
        temporal_rows = temporal_fn(event)
        assert len(temporal_rows) == 3
        assert sum(r["best"] for r in temporal_rows) == 12

        wm = _simple_weight_map()
        spatial_rows = []
        for row in temporal_rows:
            spatial_rows.extend(proportional(row, wm))

        assert len(spatial_rows) == 9
        assert sum(r["best"] for r in spatial_rows) == 12
        assert sum(r["low"] for r in spatial_rows) == 6
        assert sum(r["high"] for r in spatial_rows) == 18


# ---- Beige: edge cases ----


class TestProportionalBeige:

    def test_zero_fatality_polygon_uniform(self) -> None:
        """Polygon with no well-located fatalities -> uniform."""
        wm = SpatialWeightMap(
            admin1_weights={},
            country_weights={},
            pgid_to_gaul1={100: 10, 101: 10, 102: 10},
            pgid_to_gaul0={100: 1, 101: 1, 102: 1},
            admin1_all_cells={10: [100, 101, 102]},
            country_all_cells={1: [100, 101, 102]},
        )
        event = _make_event(
            where_prec=4, priogrid_gid=100, best=9,
        )
        result = proportional(event, wm)
        assert len(result) == 3
        assert sum(r["best"] for r in result) == 9

    def test_single_cell_polygon(self) -> None:
        """One-cell polygon: all deaths to that cell."""
        wm = SpatialWeightMap(
            admin1_weights={10: {100: 1.0}},
            country_weights={1: {100: 1.0}},
            pgid_to_gaul1={100: 10},
            pgid_to_gaul0={100: 1},
            admin1_all_cells={10: [100]},
            country_all_cells={1: [100]},
        )
        event = _make_event(
            where_prec=5, priogrid_gid=100, best=77,
        )
        result = proportional(event, wm)
        assert len(result) == 1
        assert result[0]["best"] == 77
        assert result[0]["priogrid_gid"] == 100

    def test_where_prec_3_boundary_passthrough(self) -> None:
        """where_prec=3 (boundary) passes through unchanged."""
        event = _make_event(where_prec=3, best=100)
        result = proportional(event, _simple_weight_map())
        assert result == [event]

    @pytest.mark.parametrize("where_prec", [5, 6])
    def test_an_event_in_no_unit_passes_through(self, where_prec: int) -> None:
        """An event at sea has no unit to be spread over, whatever the
        cell it falls in is labelled."""
        event = _make_event(
            where_prec=where_prec, priogrid_gid=100, best=10, unit=(-1, -1),
        )
        result = proportional(event, _simple_weight_map())
        assert result == [event]

    @pytest.mark.parametrize("where_prec", [5, 6])
    def test_an_event_whose_unit_labels_no_cell_stays_in_its_own_cell(
        self, where_prec: int,
    ) -> None:
        """A province or a country too small to win a cell. The event is
        not spread over the neighbour that labels its cell."""
        event = _make_event(
            where_prec=where_prec, priogrid_gid=100, best=10, unit=(7, 70),
        )
        result = proportional(event, _simple_weight_map())
        assert result == [event]

    def test_an_event_without_the_unit_columns_is_refused(self) -> None:
        event = _make_event(where_prec=5)
        del event["unit_gaul1_code"]
        with pytest.raises(KeyError, match="unit_gaul1_code"):
            proportional(event, _simple_weight_map())

    def test_best_zero_distributed_as_zeros(self) -> None:
        """best=0 distributes as all-zero cells."""
        event = _make_event(
            where_prec=4, priogrid_gid=100,
            best=0, low=0, high=0,
        )
        result = proportional(event, _simple_weight_map())
        assert len(result) == 3
        assert all(r["best"] == 0 for r in result)

    def test_no_priogrid_gid_passthrough(self) -> None:
        """Event with no priogrid_gid passes through."""
        event = _make_event(where_prec=5, best=10)
        del event["priogrid_gid"]
        result = proportional(event, _simple_weight_map())
        assert result == [event]

    def test_priogrid_gid_zero_passthrough(self) -> None:
        """Event with priogrid_gid=0 passes through."""
        event = _make_event(
            where_prec=5, priogrid_gid=0, best=10,
        )
        result = proportional(event, _simple_weight_map())
        assert result == [event]


class TestWeightMapBeige:

    def test_no_well_located_events(
        self, tmp_path: Path
    ) -> None:
        """All events imprecise -> empty weights, all_cells populated."""
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet", {10: 100},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet", {10: 1},
        )
        table = _events({
            "where_prec": [5, 6],
            "priogrid_gid": [10, 10],
            "best": [50, 100],
        }, gaul0={10: 1}, gaul1={10: 100})
        wm = build_spatial_weight_map(table, gaul1, gaul0)
        assert len(wm.admin1_weights) == 0
        assert 100 in wm.admin1_all_cells

    def test_multiple_events_same_cell(
        self, tmp_path: Path
    ) -> None:
        """Multiple well-located events in same cell aggregate."""
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet",
            {10: 100, 11: 100},
        )
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet",
            {10: 1, 11: 1},
        )
        table = _events({
            "where_prec": [1, 1, 1],
            "priogrid_gid": [10, 10, 11],
            "best": [30, 30, 40],
        }, gaul0={10: 1, 11: 1}, gaul1={10: 100, 11: 100})
        wm = build_spatial_weight_map(table, gaul1, gaul0)
        assert abs(wm.admin1_weights[100][10] - 0.6) < 1e-9
        assert abs(wm.admin1_weights[100][11] - 0.4) < 1e-9


# ---- Red: error paths ----


class TestRegistryRed:

    def test_unknown_strategy_raises(self) -> None:
        with pytest.raises(KeyError):
            get_spatial_distribution("nonexistent")


class TestWeightMapRed:

    def test_missing_gaul1_raises(self, tmp_path: Path) -> None:
        gaul0 = _write_gaul_parquet(
            tmp_path / "gaul0.parquet", {10: 1},
        )
        table = _events({
            "where_prec": [1],
            "priogrid_gid": [10],
            "best": [10],
        }, gaul0={10: 1}, gaul1={10: 100})
        with pytest.raises(FileNotFoundError):
            build_spatial_weight_map(
                table,
                tmp_path / "missing.parquet",
                gaul0,
            )

    def test_missing_gaul0_raises(self, tmp_path: Path) -> None:
        gaul1 = _write_gaul_parquet(
            tmp_path / "gaul1.parquet", {10: 100},
        )
        table = _events({
            "where_prec": [1],
            "priogrid_gid": [10],
            "best": [10],
        }, gaul0={10: 1}, gaul1={10: 100})
        with pytest.raises(FileNotFoundError):
            build_spatial_weight_map(
                table,
                gaul1,
                tmp_path / "missing.parquet",
            )


class TestConfigRed:

    def test_invalid_spatial_strategy_raises(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(ValueError, match="spatial"):
            ViewpointConfig(
                consolidated_path=tmp_path / "store.parquet",
                spatial_distribution_strategy="bogus",
            )


# ---- Green: production_parity profile ----


class TestProfileGreen:

    def test_production_parity_uses_passthrough(self) -> None:
        from datafactory_viewpoint.profiles import PROFILES

        overrides = PROFILES["production_parity"]
        assert (
            overrides["spatial_distribution_strategy"]
            == "passthrough"
        )


# ---- Red: ViewpointResult frozen ----


class TestViewpointResultRed:

    def test_frozen_prevents_mutation(self) -> None:
        """ViewpointResult rejects field mutation."""
        from dataclasses import FrozenInstanceError

        from datafactory_viewpoint.viewpoint_result import (
            ViewpointResult,
        )

        result = ViewpointResult(
            output_path=Path("/tmp/out.parquet"),
            n_events_input=100,
            n_events_output=90,
            n_summary_expanded=5,
            n_spatially_distributed=10,
            n_filtered=5,
            output_digest="abc123",
            version="v1",
        )
        with pytest.raises(FrozenInstanceError):
            result.version = "v2"  # type: ignore[misc]
