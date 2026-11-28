from generate import build_dataset


def test_generator_is_deterministic():
    assert build_dataset(42) == build_dataset(42)
    assert build_dataset(42) != build_dataset(7)
