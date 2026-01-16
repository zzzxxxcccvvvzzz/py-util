from my_util.utils import noop


def test_noop():
    assert noop(123) == 123
