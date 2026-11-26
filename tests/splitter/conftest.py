import pytest


@pytest.fixture(autouse=True)
def local_sockets(socket_enabled):
    """The splitter is tested over real local sockets."""
