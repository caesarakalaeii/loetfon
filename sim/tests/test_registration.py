"""The phone stays reachable, whatever happens to the server. Slow, so it has its own lab."""

import time


def rings(phone, server):
    since = phone.mark()
    server.call_phone()
    phone.expect("RINGING", since)
    server.hang_up()
    phone.expect("HANGUP|CALL FAILED", since)
    time.sleep(1)


def test_server_that_forgot_the_phone(phone, server):
    """The keepalive does not notice, a server answers OPTIONS for phones it does not know."""
    server.forget_contact()
    server.restart()
    assert server.contact() is None
    deadline = time.monotonic() + 110
    while server.contact() is None:
        assert time.monotonic() < deadline, "not reachable again within 110 s"
        time.sleep(1)
    rings(phone, server)


def test_long_outage(phone, server, network):
    """The phone waits longer after every failure, but must not sleep long after the server is back."""
    since = phone.mark()
    network.cut()
    deadline = time.monotonic() + 480
    while sum("SIP registration: retry" in line for line in phone.lines[since:]) < 4:
        assert time.monotonic() < deadline, "\n".join(phone.lines[since:][-25:])
        time.sleep(1)
    since = phone.mark()
    network.heal()
    phone.expect(r"SIP registration: registered \(200\)", since, 150)
    rings(phone, server)
