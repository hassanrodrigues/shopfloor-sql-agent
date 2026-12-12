"""Execution accuracy: strict (BIRD rule), factory rule (rounding, ranking) and contained EX."""

from evals.compare import contains_result, same_result, wilson


def test_row_order_and_repeats_do_not_matter() -> None:
    assert same_result([[1, "a"], [2, "b"], [2, "b"]], [[2, "b"], [1, "a"]])


def test_column_order_and_values_matter() -> None:
    assert not same_result([["a", 1]], [[1, "a"]])
    assert not same_result([[1.5]], [[1.25]])
    assert not same_result([[1]], [[1], [2]])


def test_int_and_float_with_same_value_match() -> None:
    assert same_result([[2]], [[2.0]])


def test_lists_and_dicts_in_rows_are_compared() -> None:
    assert same_result([[[1, 2], {"b": 1, "a": 2}]], [[[1, 2], {"a": 2, "b": 1}]])
    assert not same_result([[[1, 2]]], [[[2, 1]]])


def test_factory_rule_rounds_to_two_places_and_ranking_keeps_order() -> None:
    assert same_result([[91.004]], [[91.0]], decimals=2)
    assert not same_result([[91.01]], [[91.0]], decimals=2)
    assert same_result([["L2"], ["L1"]], [["L1"], ["L2"]])
    assert not same_result([["L2"], ["L1"]], [["L1"], ["L2"]], ordered=True)


def test_factory_rule_reads_midnight_timestamps_as_dates() -> None:
    assert same_result([["2026-09-28T00:00:00", 93.6]], [["2026-09-28", 93.6]], decimals=2)
    assert not same_result([["2026-09-28T06:00:00"]], [["2026-09-28"]], decimals=2)
    assert not same_result([["2026-09-28T00:00:00"]], [["2026-09-28"]])  # strict BIRD rule


def test_contained_result_allows_extra_columns_only() -> None:
    assert contains_result([[1204, 8, 0.66]], [[0.66]])
    assert contains_result([["L1", 3, 91.0], ["L2", 4, 93.5]], [[93.5, "L2"], [91.0, "L1"]])
    assert not contains_result([[1204, 8, 0.67]], [[0.66]])
    assert not contains_result([["L1", 91.0], ["L2", 93.5]], [["L1", 93.5], ["L2", 91.0]])
    assert contains_result([["L1", 3, 91.004]], [[91.0]], decimals=2)


def test_wilson_interval() -> None:
    low, high = wilson(15, 30)
    assert (low, high) == (0.3315, 0.6685)
    assert wilson(0, 0) == (0.0, 0.0)
