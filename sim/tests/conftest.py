import pathlib
import time

import pytest
from lab import Asterisk, Network, Phone


@pytest.fixture(scope="session")
def server():
    return Asterisk()


@pytest.fixture(scope="session")
def network():
    return Network()


@pytest.fixture(scope="module")
def booted(request, server, network):
    """One phone per test file, registered."""
    network.heal()
    server.set_password("simulated")
    phone = Phone(pathlib.Path(request.module.__file__).stem)
    phone.power_on()
    phone.expect(r"SIP registration: registered \(200\)", 0, 60)
    yield phone
    phone.power_off()
    phone.flash.unlink()


@pytest.fixture
def phone(booted, server, network):
    """The phone, idle. Whatever a test did to it, it must not have crashed or rebooted."""
    since = booted.mark()
    yield booted
    network.heal()
    if server.channels():
        server.hang_up()
        time.sleep(2)
    assert booted.process.poll() is None, "QEMU has died"
    assert not booted.crashes(since), booted.crashes(since)
