"""Calls that fail, and a server or a stranger that misbehaves."""

import os
import random
import re
import socket
import time

import pytest
from lab import SERVER_IP, tone


def works(phone):
    """The phone can still make a call."""
    since = phone.mark()
    phone.press(1)
    phone.expect("IN CALL", since)
    time.sleep(1)
    assert tone(phone.heard(1), 1000) > 0.9
    phone.hang_up(since)


@pytest.mark.parametrize("number", ["2486", "2603", "2488", "2503", "9999"])
def test_refused_call(phone, server, number):
    since = phone.mark()
    phone.command(f"dial {number}")
    phone.expect("CALL FAILED|HANGUP", since)
    time.sleep(1)
    assert server.channels() == []
    works(phone)


def test_call_that_ends_as_it_starts(phone):
    since = phone.mark()
    phone.command("dial 2001")
    phone.expect("CALL FAILED|HANGUP", since)
    works(phone)


def test_nobody_answers(phone, server):
    since = phone.mark()
    phone.command("dial 2000")
    phone.expect("CALL FAILED|HANGUP", since, 75)
    time.sleep(1)
    assert server.channels() == []
    works(phone)


def test_impatient_fingers(phone):
    """Children press everything, all the time."""
    rng = random.Random(1)
    for _ in range(60):
        phone.press(rng.choice((1, 2, 2, 3)), rng.uniform(0.03, 0.3))
        time.sleep(rng.uniform(0, 0.4))
    since = phone.mark()
    time.sleep(2)
    if phone.counters() and re.search(r"BEGIN v=1 .*state=(?!IDLE)", "\n".join(phone.lines[since:]), re.I):
        phone.press(2)
        time.sleep(3)
    time.sleep(6)
    works(phone)


def test_garbage_on_the_sip_port(phone, server):
    target = (re.search(r"10\.77\.0\.\d+", server.contact())[0], 5060)
    rng = random.Random(2)
    invite = (
        f"INVITE sip:1000@{target[0]} SIP/2.0\r\nVia: SIP/2.0/UDP {SERVER_IP}:5099;branch=z9hG4bK%d\r\n"
        f"From: <sip:x@{SERVER_IP}>;tag=1\r\nTo: <sip:1000@{target[0]}>\r\nCall-ID: %d\r\nCSeq: 1 INVITE\r\n"
        f"Contact: <sip:x@{SERVER_IP}:5099>\r\nMax-Forwards: 70\r\nContent-Type: application/sdp\r\n"
    )
    sdp = f"v=0\r\no=- 1 1 IN IP4 {SERVER_IP}\r\ns=-\r\nc=IN IP4 {SERVER_IP}\r\nt=0 0\r\nm=audio 4000 RTP/AVP 8\r\n"
    since = phone.mark()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for junk in (b"", b"\0", b"\r\n\r\n", b"SIP/2.0 200 OK\r\n\r\n", os.urandom(1400), b"INVITE " * 200):
            sock.sendto(junk, target)
        for i in range(300):
            message = bytearray(f"{invite}Content-Length: {len(sdp)}\r\n\r\n{sdp}".replace("%d", str(i)).encode())
            for _ in range(rng.randint(1, 20)):
                message[rng.randrange(len(message))] = rng.randrange(256)
            sock.sendto(message[: rng.randint(1, len(message))], target)
            time.sleep(0.01)
        sock.sendto(f"{invite}Content-Length: 99999\r\n\r\n{sdp}".replace("%d", "7777").encode(), target)
        sock.sendto((invite.replace("%d", "8888") + "X-Long: " + "a" * 1300 + "\r\n\r\n").encode(), target)
    time.sleep(3)
    if any("RINGING" in line for line in phone.lines[since:]):
        # Some were still good enough to ring. Nobody answers, the phone has to give up by itself.
        phone.expect("CALL FAILED|HANGUP", since, 75)
        phone.expect("-> idle", since, 45)
        time.sleep(1)
    works(phone)
