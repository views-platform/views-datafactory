"""The producer's unit totals: the consumer function's numbers, minus its traps.

``sum_by_unit`` replaces ``grid_to_country_month`` on the producer path (#722),
so the served country table must not change. The first class pins that: on any
grid whose unit codes are positive or −1, the two give identical frames. The
others pin where they are meant to differ, which is why the producer has its
own copy: a negative unit code other than −1 is a real unit (the Azores,
ADR-043), and a gap in the unit codes or a non-count feature is refused.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from datafactory_adapters.grid_to_country_month import grid_to_country_month
from datafactory_compilation.unit_aggregation import NO_UNIT_CODE, sum_by_unit

N_T, N_H, N_W = 3, 6, 8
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


class TestSameNumbersAsTheConsumerFunction:
    """The served country table must not change when the producer switches."""

    @pytest.mark.parametrize("seed", range(5))
    def test_identical_frames_on_positive_and_no_unit_codes(self, seed: int) -> None:
        values, unit_codes, pgids = _grid(seed, [NO_UNIT_CODE, 4, 17, 223])
        cells = set(range(1, N_H * N_W + 1, 2))

        ours = sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                           cells, key="country_id")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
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
        values, unit_codes, pgids = _grid(0, [NO_UNIT_CODE, -3727, 5])
        table = sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                            set(pgids.ravel().tolist()), key="gaul1_code")
        units = set(table.index.get_level_values("gaul1_code"))
        assert -3727 in units
        assert NO_UNIT_CODE not in units

    def test_the_key_column_is_named_by_the_caller(self) -> None:
        values, unit_codes, pgids = _grid(1, [3, 5])
        table = sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                            {1, 2, 3}, key="gaul1_code")
        assert list(table.index.names) == ["month_id", "gaul1_code"]

    def test_months_are_the_ones_passed_in(self) -> None:
        values, unit_codes, pgids = _grid(2, [3])
        table = sum_by_unit(values, unit_codes, pgids, np.array([7, 8, 9]),
                            FEATURES, AGG, {1, 2}, key="k")
        assert sorted(set(table.index.get_level_values("month_id"))) == [7, 8, 9]


class TestRefusals:
    def test_a_feature_that_is_not_a_count_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(3, [3])
        with pytest.raises(ValueError, match="not declared extensive"):
            sum_by_unit(values, unit_codes, pgids, MONTH_IDS,
                        ["ged_sb_best", "vdem_v2x_libdem"], AGG, {1}, key="k")

    def test_a_gap_in_the_unit_codes_inside_the_cells_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(4, [3])
        unit_codes[0, 0, 0] = np.nan
        with pytest.raises(ValueError, match="no k code at all"):
            sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                        {1}, key="k")

    def test_a_gap_outside_the_cells_is_not_read(self) -> None:
        values, unit_codes, pgids = _grid(5, [3])
        unit_codes[:, 0, 0] = np.nan  # pgid 1
        sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                    {2, 3}, key="k")

    def test_a_gap_in_a_count_inside_the_cells_is_refused(self) -> None:
        # The consumer function refuses this too; a gap summed is a zero.
        values, unit_codes, pgids = _grid(7, [3])
        values[1, 0, 0, 0] = np.nan  # pgid 1, ged_sb_best
        with pytest.raises(ValueError, match="have NaN inside the declared cells"):
            sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                        {1}, key="k")

    def test_a_gap_in_a_count_outside_the_cells_is_not_read(self) -> None:
        # The consumer function sums such a grid; so must the producer.
        values, unit_codes, pgids = _grid(8, [3])
        values[:, 0, 0, :] = np.nan  # pgid 1
        sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                    {2, 3}, key="k")

    def test_a_static_feature_is_refused(self) -> None:
        values, unit_codes, pgids = _grid(9, [3])
        with pytest.raises(ValueError, match="not declared extensive"):
            sum_by_unit(values, unit_codes, pgids, MONTH_IDS,
                        ["ged_sb_best", "gaul0_code"], AGG, {1}, key="k")

    def test_unit_codes_of_another_shape_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(6, [3])
        with pytest.raises(ValueError, match="do not describe the same grid"):
            sum_by_unit(values, unit_codes[:, :-1], pgids, MONTH_IDS, FEATURES,
                        AGG, {1}, key="k")

    def test_cell_ids_of_another_shape_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(10, [3])
        with pytest.raises(ValueError, match="do not describe the same grid"):
            sum_by_unit(values, unit_codes, pgids[:-1], MONTH_IDS, FEATURES,
                        AGG, {1}, key="k")

    def test_month_ids_of_another_length_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(11, [3])
        with pytest.raises(ValueError, match="month ids and"):
            sum_by_unit(values, unit_codes, pgids, MONTH_IDS[:2], FEATURES,
                        AGG, {1}, key="k")

    def test_feature_names_of_another_length_are_refused(self) -> None:
        values, unit_codes, pgids = _grid(12, [3])
        with pytest.raises(ValueError, match="feature names for a grid"):
            sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES[:1],
                        AGG, {1}, key="k")


class TestConservation:
    """ADR-040, Invariant 1: every count inside the cells is in exactly one row,
    unless its cell has no unit."""

    @pytest.mark.parametrize("seed", range(5))
    def test_totals_plus_no_unit_cells_equal_the_grid(self, seed: int) -> None:
        values, unit_codes, pgids = _grid(seed, [NO_UNIT_CODE, -3727, 4, 17])
        cells = set(range(1, N_H * N_W + 1, 3))
        table = sum_by_unit(values, unit_codes, pgids, MONTH_IDS, FEATURES, AGG,
                            cells, key="k")
        inside = np.isin(pgids, list(cells))
        no_unit = unit_codes[0] == NO_UNIT_CODE
        for i, feature in enumerate(FEATURES):
            grid_total = values[:, inside, i].astype(np.float64).sum()
            unassigned = values[:, inside & no_unit, i].astype(np.float64).sum()
            assert table[feature].astype(np.float64).sum() + unassigned == (
                pytest.approx(grid_total))
