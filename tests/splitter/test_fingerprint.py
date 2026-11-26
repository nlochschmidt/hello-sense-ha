import pytest

from hello_sense_splitter.splitter import is_sense_hello
from tests.splitter.hellos import LOOKALIKES, sense_hello


def test_recognises_the_sense():
    assert is_sense_hello(sense_hello())


@pytest.mark.parametrize("hello", LOOKALIKES.values(), ids=LOOKALIKES.keys())
def test_anything_else_is_not_the_sense(hello):
    assert not is_sense_hello(hello)
