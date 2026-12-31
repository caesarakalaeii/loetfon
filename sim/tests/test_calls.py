"""What the phone is for."""

import time

import pytest
from lab import gaps, save_wav, tone

# QEMU on a busy computer loses a packet now and then, so this only tells broken from working.
MAX_GAPS = 0.1


def test_registers_with_its_address(phone, server):
    assert "@10.77.0." in server.contact()


@pytest.mark.xfail(
    strict=True,
    reason="With a host name as registrar the first DNS query fails before the network is up. That counts as a "
    "failed registration, and the phone waits 30 s. SipRegistration::begin_ only waits for an address after DNS.",
)
def test_registers_soon_after_it_has_an_address(phone):
    address = next(i for i, line in enumerate(phone.lines) if "IP Address: 10.77.0." in line)
    registered = next(i for i, line in enumerate(phone.lines) if "registered (200)" in line)
    assert phone.times[registered] - phone.times[address] < 10


def test_button_1_calls_and_both_sides_hear_each_other(phone, server):
    since = phone.mark()
    phone.press(1)
    phone.expect("IN CALL", since)
    time.sleep(2)
    before = phone.counters()
    started = time.monotonic()
    at_phone, at_server = phone.heard(5), server.heard(5)
    after = phone.counters()
    seconds = time.monotonic() - started
    save_wav(phone.dir / "at-phone.wav", at_phone)
    save_wav(phone.dir / "at-server.wav", at_server)
    assert tone(at_phone, 1000) > 0.9
    assert tone(at_server, 440) > 0.9
    assert gaps(at_phone) < MAX_GAPS
    assert gaps(at_server) < MAX_GAPS
    for counter in ("tx_packets", "rx_packets"):
        assert (after[counter] - before[counter]) / seconds == pytest.approx(50, rel=0.1)
    assert after["missing"] - before["missing"] < 0.05 * (after["rx_packets"] - before["rx_packets"])

    phone.hang_up(since)
    assert server.channels() == []


def test_microphone_is_only_on_during_a_call(phone, server):
    since = phone.mark()
    server.call_phone()
    phone.expect("RINGING", since)
    time.sleep(2)
    assert not any("sim.microphone" in line and "on" in line.split()[-1:] for line in phone.lines[since:])
    phone.press(2)
    phone.expect(r"sim\.microphone.*: on", since)
    phone.hang_up(since)
    phone.expect(r"sim\.microphone.*: off", since)


def test_answers_an_incoming_call(phone, server):
    since = phone.mark()
    server.call_phone()
    phone.expect("RINGING: .*(Ada|4242)", since)
    phone.press(2)
    phone.expect("IN CALL", since)
    time.sleep(2)
    assert tone(phone.heard(2), 1000) > 0.9
    assert tone(server.heard(2), 440) > 0.9
    server.hang_up()
    phone.expect("HANGUP", since)


def test_does_not_answer_by_itself(phone, server):
    since = phone.mark()
    server.call_phone(seconds=8)
    phone.expect("RINGING", since)
    phone.expect("HANGUP|CALL FAILED", since, 15)
    assert not any("IN CALL" in line for line in phone.lines[since:])


def test_button_2_plays_the_announcement_until_the_server_hangs_up(phone):
    since = phone.mark()
    phone.press(2)
    phone.expect("IN CALL", since)
    time.sleep(1)
    assert tone(phone.heard(1.5), 500) > 0.9
    phone.expect("HANGUP", since)


def test_can_give_up_while_it_rings(phone, server):
    since = phone.mark()
    phone.command("dial 2000")
    time.sleep(2)
    assert server.channels()
    phone.press(2)
    phone.expect("HANGUP|CALL FAILED", since)
    time.sleep(1)
    assert server.channels() == []
    test_button_2_plays_the_announcement_until_the_server_hangs_up(phone)


def test_second_caller_hears_busy(phone, server):
    since = phone.mark()
    phone.press(1)
    phone.expect("IN CALL", since)
    server.call_phone()
    time.sleep(2)
    assert len(server.channels()) == 1
    assert tone(phone.heard(2), 1000) > 0.9
    phone.hang_up(since)


def test_twenty_calls_do_not_eat_memory(phone, server):
    def call():
        since = phone.mark()
        phone.command("dial 2345")
        phone.expect("IN CALL", since)
        time.sleep(0.5)
        phone.hang_up(since)

    for _ in range(3):
        call()
    time.sleep(2)
    before = phone.heap()
    for _ in range(20):
        call()
    time.sleep(2)
    after = phone.heap()
    assert before[0] - after[0] < 2000, (before, after)
    assert before[1] - after[1] < 20000, (before, after)
