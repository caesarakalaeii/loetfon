"""Bad air, dead servers, empty batteries."""

import time

from lab import gaps, tone


def call(phone):
    since = phone.mark()
    phone.press(1)
    phone.expect("IN CALL", since, 30)
    time.sleep(2)
    return since


def test_lost_packets_are_counted_and_the_call_goes_on(phone, network):
    since = call(phone)
    before = phone.counters()
    network.impair("loss", "5%")
    audio = phone.heard(10)
    network.heal()
    after = phone.counters()
    missing = after["missing"] - before["missing"]
    assert 10 < missing < 50  # 5 % of about 550
    assert tone(audio, 1000) > 0.85
    phone.hang_up(since)


def test_jitter_the_buffer_should_absorb(phone, network):
    since = call(phone)
    before = phone.counters()
    network.impair("delay", "40ms", "8ms")
    time.sleep(1)
    audio = phone.heard(8)
    after = phone.counters()
    assert tone(audio, 1000) > 0.9
    assert gaps(audio) < 0.1
    assert after["late"] - before["late"] < 20
    phone.hang_up(since)


def test_signaling_survives_loss(phone, network):
    network.impair("loss", "25%")
    for _ in range(3):
        since = phone.mark()
        phone.press(1)
        phone.expect("IN CALL", since, 30)
        phone.press(2)
        phone.expect("-> idle", since, 40)
        time.sleep(1)


def test_short_hole_in_a_call(phone, server, network):
    """As when the phone moves to the next access point."""
    since = call(phone)
    network.cut()
    time.sleep(3)
    network.heal()
    time.sleep(2)
    assert tone(phone.heard(2), 1000) > 0.9
    assert tone(server.heard(2), 440) > 0.9
    phone.hang_up(since)


def test_cable_out_and_in(phone, server):
    """The phone notices that the network is gone, and gets it back."""
    since = phone.mark()
    phone.monitor("set_link net off")
    time.sleep(8)
    phone.monitor("set_link net on")
    time.sleep(12)
    phone.hang_up(call(phone))


def test_server_gone_during_a_call(phone, server, network):
    """The call has to end by itself, otherwise the phone is stuck in it."""
    since = call(phone)
    network.cut()
    phone.expect("HANGUP|CALL FAILED", since, 90)
    phone.expect("-> idle", since, 45)
    since = phone.mark()
    network.heal()
    # The registration has run out in the meantime. Without one the phone cannot call either.
    phone.expect(r"SIP registration: registered", since, 130)
    phone.hang_up(call(phone))


def test_batteries_out_during_a_call(phone, server):
    call(phone)
    since = phone.mark()
    phone.power_off()
    phone.power_on()
    phone.expect(r"SIP registration: registered \(200\)", since, 60)
    phone.hang_up(call(phone))


def test_wrong_password_and_then_the_right_one(phone, server):
    server.forget_contact()
    server.set_password("something else")
    since = phone.mark()
    phone.power_off()
    phone.power_on()
    failure = phone.expect(r"SIP registration: \S+ \((40[13])\)", since, 60)
    assert "registered" not in failure[0]
    assert server.contact() is None
    server.set_password("simulated")
    phone.expect(r"SIP registration: registered \(200\)", since, 360)


def test_server_that_is_late(phone, network):
    """Everybody turns on their phone at once, or the server starts after the phone."""
    since = phone.mark()
    network.cut()
    phone.power_off()
    phone.power_on()
    time.sleep(40)
    network.heal()
    phone.expect(r"SIP registration: registered \(200\)", since, 120)
    phone.hang_up(call(phone))
