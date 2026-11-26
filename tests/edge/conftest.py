import pytest


@pytest.fixture(autouse=True)
def local_sockets(socket_enabled):
    """The edge is tested over real sockets on 127.0.0.1, the way the Sense uses it."""
