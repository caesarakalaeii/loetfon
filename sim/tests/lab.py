"""The phone in QEMU, the Asterisk it talks to, and the network between them."""

import array
import math
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import wave

OUT = pathlib.Path("/out")
REC = pathlib.Path("/rec")
FLASH_SIZE = 16 << 20
SERVER_IP = "10.77.0.1"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
CRASH = re.compile(
    r"Guru Meditation|abort\(\) was called|assert failed|Backtrace:|Stack canary|stack overflow in task"
    r"|CORRUPT HEAP|[Ww]atchdog got triggered|rst:0x(?!1 )"
)
BUTTON_PINS = {1: 0, 2: 47, 3: 48}


class Phone:
    """One ESP32-S3 with its flash. Turning it off and on again keeps the flash."""

    def __init__(self, name):
        self.dir = OUT / name
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)
        self.flash = self.dir / "flash.bin"
        firmware = pathlib.Path("/firmware.bin").read_bytes()
        self.flash.write_bytes(firmware + b"\xff" * (FLASH_SIZE - len(firmware)))
        self.lines = []
        self.times = []
        self.echo = False
        self.changed = threading.Condition()
        self.process = None
        self.speaker = self.dir / "speaker.pcm"
        self.speaker.touch()

    def power_on(self):
        self.monitor_path = self.dir / "monitor.sock"
        self.monitor_path.unlink(missing_ok=True)
        # fmt: off
        self.process = subprocess.Popen([
            # A call takes most of a host core. When others get in the way, packets are lost.
            "nice", "-n", "-10", "qemu-system-xtensa", "-M", "esp32s3", "-m", "8M", "-display", "none",
            "-global", "driver=ssi_psram,property=is_octal,value=true",
            "-drive", f"file={self.flash},if=mtd,format=raw",
            "-nic", "tap,model=open_eth,id=net,ifname=tap0,script=no,downscript=no",
            "-serial", "stdio", "-semihosting",  # for speaker.pcm
            "-monitor", f"unix:{self.monitor_path},server=on,wait=off",
        ], cwd=self.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        # fmt: on
        threading.Thread(target=self._read, args=(self.process,), daemon=True).start()

    def power_off(self):
        """Like pulling the batteries: nobody gets to say goodbye."""
        if self.process:
            self.process.kill()
            self.process.wait()
            self.process = None

    def _read(self, process):
        with open(self.dir / "phone.log", "a") as log:
            for raw in process.stdout:
                line = ANSI.sub("", raw.decode(errors="replace")).rstrip()
                log.write(f"{time.time():.3f} {line}\n")
                log.flush()
                if self.echo:
                    print(line, flush=True)
                with self.changed:
                    self.lines.append(line)
                    self.times.append(time.monotonic())
                    self.changed.notify_all()

    def mark(self):
        """A point in the log, for the since= of expect()."""
        return len(self.lines)

    def expect(self, pattern, since, timeout=15):
        """Waits until a line after the mark matches, and returns the match."""
        regex = re.compile(pattern)
        deadline = time.monotonic() + timeout
        position = since
        with self.changed:
            while True:
                while position < len(self.lines):
                    if match := regex.search(self.lines[position]):
                        return match
                    position += 1
                left = deadline - time.monotonic()
                if left <= 0 or (self.process and self.process.poll() is not None):
                    tail = "\n".join(self.lines[since:][-25:])
                    raise AssertionError(f"phone never logged {pattern!r} within {timeout} s. Its log:\n{tail}")
                self.changed.wait(left)

    def crashes(self, since=0):
        return [line for line in self.lines[since:] if CRASH.search(line)]

    def command(self, text):
        self.process.stdin.write(text.encode() + b"\n")
        self.process.stdin.flush()

    def press(self, button, seconds=0.2):
        self.command(f"pin {BUTTON_PINS[button]} 0")
        time.sleep(seconds)
        self.command(f"pin {BUTTON_PINS[button]} 1")
        time.sleep(0.1)

    def hang_up(self, since):
        """Button 2, and wait until the phone is ready for the next call."""
        self.press(2)
        self.expect("HANGUP", since)
        self.expect("-> idle", since)
        time.sleep(1)

    def monitor(self, command):
        with socket.socket(socket.AF_UNIX) as sock:
            sock.connect(str(self.monitor_path))
            sock.sendall(command.encode() + b"\n")
            time.sleep(0.2)

    def counters(self):
        """The numbers of dump_diagnostics, which button 3 writes to the log."""
        # The phone also writes them by itself every 10 s, and ignores a request within a second of
        # the last one. So press until a report begins, and read that one from its beginning.
        for _ in range(5):
            since = self.mark()
            self.press(3)
            time.sleep(1.1)
            begin = next((i for i in range(since, self.mark()) if "BEGIN v=1" in self.lines[i]), None)
            if begin is not None:
                break
        assert begin is not None, "button 3 does nothing"
        self.expect(r"END v=1", begin)
        text = "\n".join(self.lines[begin:])
        return {key: int(value) for key, value in re.findall(r"(\w+)=(\d+)\b", text)}

    def heap(self):
        since = self.mark()
        self.command("heap")
        match = self.expect(r"heap: internal=(\d+) psram=(\d+)", since)
        return int(match[1]), int(match[2])

    def heard(self, seconds):
        """The next seconds out of the speaker."""
        start = self.speaker.stat().st_size // 2 * 2
        time.sleep(seconds)
        with open(self.speaker, "rb") as file:
            file.seek(start)
            data = file.read()
        return array.array("h", data[: len(data) // 2 * 2]), 16000


class Asterisk:
    """The SIP server, through its manager interface."""

    def __init__(self):
        self.connect()

    def connect(self, timeout=30):
        deadline = time.monotonic() + timeout
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", 5038), 5)
                self.file = self.sock.makefile("r", errors="replace")
                self.file.readline()
                if self.action("Login", Username="sim", Secret="sim", Events="off")["Response"] == "Success":
                    self.command("core waitfullybooted")
                    return
            except (OSError, KeyError):
                pass
            if time.monotonic() > deadline:
                raise AssertionError("Asterisk does not answer")
            time.sleep(0.5)

    def action(self, name, **fields):
        text = "".join(f"{key}: {value}\r\n" for key, value in {"Action": name, **fields}.items())
        self.sock.sendall(text.encode() + b"\r\n")
        reply = {}
        while line := self.file.readline().rstrip("\r\n"):
            key, _, value = line.partition(": ")
            reply[key] = f"{reply[key]}\n{value}" if key in reply else value
        return reply

    def command(self, text):
        return self.action("Command", Command=text).get("Output", "")

    def restart(self):
        """The server crashes and comes back. It remembers nothing of its calls."""
        try:
            self.command("core restart now")
        except OSError:
            pass
        time.sleep(1)
        self.connect()

    def contact(self):
        """Where the server would send a call for the phone, or None."""
        match = re.search(r"Contact:\s+1000/(\S+)", self.command("pjsip show contacts"))
        return match and match[1]

    def forget_contact(self):
        for key in re.findall(r"^/registrar/(contact/\S+?):", self.command("database show registrar"), re.M):
            self.command(f'database del registrar "{key}"')

    def set_password(self, password):
        pathlib.Path("/accounts/1000.conf").write_text(
            f"[1000]\ntype=auth\nauth_type=userpass\nusername=1000\npassword={password}\n"
        )
        self.command("module reload res_pjsip.so")
        time.sleep(1)

    def call_phone(self, seconds=30):
        """Somebody calls the phone. Once it answers they hum 1000 Hz and listen."""
        reply = self.action(
            "Originate",
            Channel="PJSIP/1000",
            Context="talk",
            Exten="s",
            Priority=1,
            CallerID='"Ada" <4242>',
            Timeout=seconds * 1000,
            Async="true",
        )
        assert reply["Response"] == "Success", reply

    def channels(self):
        return re.findall(r"^(PJSIP/1000-\S+?)!", self.command("core show channels concise"), re.M)

    def hang_up(self):
        for channel in self.channels():
            self.action("Hangup", Channel=channel)

    def recording(self):
        """What the other side has heard so far in the current call."""
        files = [f for f in REC.glob("*.wav") if not f.name.endswith("-mix.wav")]
        return max(files, key=lambda f: f.stat().st_mtime)

    def heard(self, seconds):
        """The next seconds that arrive at the other side.

        Asterisk writes in pieces of 2 s, so this first waits for one that ends now.
        """
        path = self.recording()
        start = self._grows(path, path.stat().st_size + 1)
        self._grows(path, start + int(seconds * 16000))
        with open(path, "rb") as file:
            file.seek(start // 2 * 2)
            data = file.read(int(seconds * 16000))
        return array.array("h", data), 8000

    @staticmethod
    def _grows(path, size, timeout=15):
        deadline = time.monotonic() + timeout
        while path.stat().st_size < size:
            assert time.monotonic() < deadline, "no audio arrives at the server"
            time.sleep(0.05)
        return path.stat().st_size


def tone(audio, hz):
    """The share of the signal's energy that is at hz, from 0 to 1. Silence is 0."""
    samples, rate = audio
    block = rate // 10
    total = wanted = 0.0
    for start in range(0, len(samples) - block + 1, block):
        part = samples[start : start + block]
        coefficient = 2 * math.cos(2 * math.pi * hz / rate)
        a = b = 0.0
        for sample in part:
            a, b = sample + coefficient * a - b, a
        wanted += (a * a + b * b - coefficient * a * b) * 2 / block
        total += sum(sample * sample for sample in part)
    return wanted / total if total else 0.0


def gaps(audio):
    """The share of 10 ms pieces that are silent."""
    samples, rate = audio
    block = rate // 100
    pieces = [max(map(abs, samples[i : i + block])) for i in range(0, len(samples) - block + 1, block)]
    return sum(piece < 50 for piece in pieces) / len(pieces) if pieces else 1.0


def save_wav(path, audio):
    samples, rate = audio
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(samples.tobytes())


class Network:
    """The air between phone and server."""

    @staticmethod
    def _tc(*args, check=True):
        subprocess.run(["tc", *args], check=check, capture_output=not check)

    def heal(self):
        self._tc("qdisc", "del", "dev", "tap0", "root", check=False)
        self._tc("qdisc", "del", "dev", "tap0", "ingress", check=False)

    def impair(self, *netem):
        """Impairs what the phone receives. The arguments are those of tc-netem."""
        self._tc("qdisc", "replace", "dev", "tap0", "root", "netem", *netem)

    def cut(self):
        """Loses everything in both directions, but the phone still thinks it is connected."""
        self.impair("loss", "100%")
        self._tc("qdisc", "add", "dev", "tap0", "ingress")
        self._tc("filter", "add", "dev", "tap0", "parent", "ffff:", "matchall", "action", "drop")


HELP = """\
  1, 2, 3        press a button
  dial <number>  2345 answers, 2346 echoes, 0310 announcement, 2486 busy, 2000 never answers
  ring           have the server call the phone
  hangup         the other side hangs up
  loss <percent> / cut / heal
  heap, quit"""


def console():
    phone, server, network = Phone("phone"), Asterisk(), Network()
    phone.echo = True
    phone.power_on()
    print(HELP)
    for line in sys.stdin:
        word, _, rest = line.strip().partition(" ")
        if word in ("1", "2", "3"):
            phone.press(int(word))
        elif word in ("dial", "heap"):
            phone.command(line.strip())
        elif word == "ring":
            server.call_phone()
        elif word == "hangup":
            server.hang_up()
        elif word == "loss":
            network.impair("loss", f"{float(rest)}%")
        elif word in ("cut", "heal"):
            getattr(network, word)()
        elif word == "quit":
            break
        elif word:
            print(HELP)
    phone.power_off()
    phone.flash.unlink()


if __name__ == "__main__":
    console()
