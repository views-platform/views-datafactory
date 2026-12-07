"""The producer's unit totals: the consumer function's numbers, minus its traps.

``sum_by_unit`` replaces ``grid_to_country_month`` on the producer path (#722),
so the served country table must not change. The first class pins that: on any
grid whose declared cells all carry a positive code, the two give identical
frames. The others pin where they are meant to differ, which is why the
producer has its own copy. A negative code is a real unit (the Azores,
ADR-043). A declared cell with no unit (-1), a gap in a count, or a code that
is not a whole number is refused rather than dropped, so every value inside
the cells lands in exactly one row (ADR-040, ADR-057).

The no-unit code is written as the literal -1 throughout, not as the module's
constant, so a change to that constant is caught here.
"""

from __future__ import annotations

import numpy as np
import pytest

from datafactory_adapters.grid_to_country_month import grid_to_country_month
from datafactory_compilation.unit_aggregation import sum_by_unit

N_T, N_H, N_W = 3, 6, 8
ALL_CELLS = set(range(1, N_H * N_W + 1))
FEATURES = ["ged_sb_best", "acled_count"]
AGG = {"ged_sb_best": "extensive", "acled_count": "extensive",
       "gaul0_code": "static", "vdem_v2x_libdem": "intensive"}
# January 2020 onward: (2020 - 1980) * 12 + 1 = 481.
MONTH_IDS = np.array([481, 482, 483])
TIME = np.array(["2020-01", "2020-02", "2020-03"], dtype="datetime64[M]")


def _grid(seed: int, codes: list[int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    values = rng.integers(0, 9, size=(N_T, N_H, N_W, len(FEATURES))).astype(np.float32)
    unit = rng.choice(codes, size=(N_H, N_W)).astype(np.float32)
    unit_codes = np.broadcast_to(unit, (N_T, N_H, N_W)).copy()
    pgids = np.arange(1, N_H * N_W + 1).reshape(N_H, N_W)
    return values, unit_codes, pgids


def _sum(values, unit_codes, pgids, cells, *, features=FEATURES, months=MONTH_IDS,
         key="k"):
    return sum_by_unit(values, unit_codes, pgids, months, features, AGG, cells,
                       key=key, unit_feature="gaul0_code")


def _coded(unit_codes: np.ndarray, pgids: np.ndarray) -> set[int]:
    """The cells whose code is not -1: what a declared unit-table region holds."""
    return set(pgids[unit_codes[0] != -1].tolist())


class TestSameNumbersAsTheConsumerFunction:
    """The served country table must not change when the producer switches."""

    @pytest.mark.parametrize("seed", range(5))
    def test_identical_frames_over_cells_with_a_unit(self, seed: int) -> None:
        import pandas as pd

        values, unit_codes, pgids = _grid(seed, [-1, 4, 17, 223])
        cells = _coded(unit_codes, pgids) & set(range(1, N_H * N_W + 1, 2))

        ours = _sum(values, unit_codes, pgids, cells, key="country_id")
        theirs = grid_to_country_month(
            np.concatenate([values, unit_codes[..., None]], axis=-1),
            pgids, TIME, [*FEATURES, "gaul0_code"],
            land_pgids=cells, month_id_epoch=1980, feature_agg_types=AGG,
        )

        pd.testing.assert_frame_equal(ours, theirs, check_exact=True)
        assert ours.to_csv() == theirs.to_csv()


class TestWhereItDiffersOnPurpose:
    def test_a_negative_code_other_than_minus_one_is_a_unit(self) -> None:
        # The Azores carry -3727..-3730 at admin-1 and admin-2 (ADR-043).
        values, unit_codes, pgids = _grid(0, [-1, -3727, 5])
        table = _sum(values, unit_codes, pgids, _coded(unit_codes, pgids),
                     key="gaul1_code")
        assert -3727 in set(table.index.get_level_values("gaul1_code"))

    def test_a_declared_cell_with_no_unit_is_refused_not_dropped(self) -> None:
        # The consumer function drops it with a warning; a declared table
        # cell set must hold only cells with a unit (ADR-057).
        values, unit_codes, pgids = _grid(1, [-1, 5])
        assert (unit_codes == -1).any()
        with pytest.raises(ValueError, match=r"gaul0_code -1 \(no unit\)"):
            _sum(values, unit_codes, pgids, ALL_CELLS)

    def test_the_key_column_is_named_by_the_caller(self) -> None:
        values, unit_codes, pgids = _grid(1, [3, 5])
        table = _sum(values, unit_codes, pgids, {1, 2, 3}, key="gaul1_code")
        assert list(table.index.names) == ["month_id", "gaul1_code"]

    def test_months_are_the_ones_passed_in(self) -> None:
        values, unit_codes, pgids = _grid(2, [3])
        table = _sum(values, unit_codes, pgids, {1, 2}, months=np.array([7, 8, 9]))
        assert sorted(set(table.index.get_level_values("month_id"))) == [7, 8, 9]


class TestConservation:
    """ADR-040, Invariant 1: every count inside the cells is in exactly one row."""

    @pytest.mark.parametrize("seed", range(5))
    def test_unit_totals_equal_the_grid_over_the_cells(self, seed: int) -> None:
        values, unit_codes, pgids = _grid(seed, [-3727, 4, 17])
        cells = set(range(1, N_H * N_W + 1, 3))
        table = _sum(values, unit_codes, pgids, cells)
        inside = np.isin(pgids, list(cells))
        for i, feature in enumerate(FEATURES):
            grid_total = values[:, inside, i].astype(np.float64).sum()
            assert table[feature].astype(np.float64).sum() == pytest.approx(grid_total)

    def test_every_month_has_rows(self) -> None:
        values, unit_codes, pgids = _grid(3, [4])
        table = _sum(values, unit_codes, pgids, {5})
        assert sorted(set(table.index.get_level_values("month_id"))) == [481, 482, 483]


class TestRefusals:
    def test_a_feature_that_is_not_a_count_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(3, [3])
        with pytest.raises(ValueError, match="not declared extensive"):
            _sum(values, unit_codes, pgids, {1},
                 features=["ged_sb_best", "vdem_v2x_libdem"])

    def test_a_static_feature_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(9, [3])
        with pytest.raises(ValueError, match="not declared extensive"):
            _sum(values, unit_codes, pgids, {1}, features=["ged_sb_best", "gaul0_code"])

    def test_a_repeated_feature_name_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(13, [3])
        with pytest.raises(ValueError, match="non-empty and unique"):
            _sum(values, unit_codes, pgids, {1}, features=["ged_sb_best"] * 2)

    def test_a_declared_cell_outside_the_grid_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(17, [3])
        with pytest.raises(ValueError, match="declared cell.s. are not in the grid"):
            _sum(values, unit_codes, pgids, {1, 999_999})

    def test_no_cells_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(14, [3])
        with pytest.raises(ValueError, match="no cells were declared"):
            _sum(values, unit_codes, pgids, set())

    def test_a_gap_in_the_unit_codes_inside_the_cells_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(4, [3])
        unit_codes[1, 0, 0] = np.nan  # pgid 1, a later month
        with pytest.raises(ValueError, match="missing or not a whole number"):
            _sum(values, unit_codes, pgids, {1})

    @pytest.mark.parametrize("bad", [np.inf, 0.5, -1.5])
    def test_a_code_that_is_not_a_whole_number_is_refused(self, bad: float) -> None:
        values, unit_codes, pgids = _grid(15, [3])
        unit_codes[2, 0, 1] = bad  # pgid 2
        with pytest.raises(ValueError, match="missing or not a whole number"):
            _sum(values, unit_codes, pgids, {2})

    def test_a_gap_outside_the_cells_is_not_read(self) -> None:
        values, unit_codes, pgids = _grid(5, [3])
        unit_codes[:, 0, 0] = np.nan  # pgid 1
        values[:, 0, 0, :] = np.nan
        _sum(values, unit_codes, pgids, {2, 3})

    def test_a_gap_in_a_count_inside_the_cells_is_refused(self) -> None:
        # The consumer function refuses this too; a gap summed is a zero.
        values, unit_codes, pgids = _grid(7, [3])
        values[1, 0, 0, 0] = np.nan  # pgid 1, ged_sb_best
        with pytest.raises(ValueError, match="have NaN inside the declared cells"):
            _sum(values, unit_codes, pgids, {1})

    def test_unit_codes_of_another_shape_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(6, [3])
        with pytest.raises(ValueError, match="do not describe the same grid"):
            _sum(values, unit_codes[:, :-1], pgids, {1})

    def test_cell_ids_of_another_shape_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(10, [3])
        with pytest.raises(ValueError, match="do not describe the same grid"):
            _sum(values, unit_codes, pgids[:-1], {1})

    def test_month_ids_of_another_length_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(11, [3])
        with pytest.raises(ValueError, match="month ids and"):
            _sum(values, unit_codes, pgids, {1}, months=MONTH_IDS[:2])

    def test_feature_names_of_another_length_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(12, [3])
        with pytest.raises(ValueError, match="feature names for a grid"):
            _sum(values, unit_codes, pgids, {1}, features=FEATURES[:1])

    def test_every_refusal_is_logged_first(
        self, caplog: pytest.LogCaptureFixture,
    ) -> None:
        values, unit_codes, pgids = _grid(16, [3])
        with pytest.raises(ValueError):
            _sum(values, unit_codes, pgids, set())
        assert any(r.levelname == "ERROR" for r in caplog.records)
