import pytest

from tests.edge.test_tls import credentials


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Let Home Assistant load the integration from custom_components/."""


@pytest.fixture(autouse=True)
def local_sockets(socket_enabled):
    """The integration serves the Sense on real local ports."""


@pytest.fixture(scope="session")
def tls():
    return credentials()
