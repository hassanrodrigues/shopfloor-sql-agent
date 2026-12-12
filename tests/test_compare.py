"""Execution accuracy compares result rows as sets, like the official BIRD evaluator."""

from evals.compare import same_result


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
