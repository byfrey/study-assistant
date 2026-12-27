import math
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from study_assistant import remote
from study_assistant.board import Bma456, Board
from study_assistant.config import Config, load
from study_assistant.notify import Notifier
from study_assistant.steps import StepDetector


class Settings(unittest.TestCase):
    def file(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "c.toml"
        path.write_text(text)
        return path

    def test_file_and_secrets(self):
        config = load(self.file('name = "Mira"\nled = 0'), {"STUDY_TOKEN": "t"})
        self.assertEqual((config.name, config.led, config.token, config.work_minutes), ("Mira", 0, "t", 30))

    def test_mistakes_are_explained(self):
        for text, message in (("wrk = 3", "unknown settings"), ("led = 22", "same GPIO pin"), ("work_minutes = 0", "above 0"),
                              ("air_warning = 900", "below air_critical"), ("cancel_seconds = 9", "below end_seconds")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, message):
                load(self.file(text), {})

    def test_example_is_valid(self):
        self.assertEqual(load(Path(__file__).parent.parent / "config.example.toml", {}), Config(name="Alex"))


class Steps(unittest.TestCase):
    def walk(self, steps_per_second, strength, seconds=20):
        detector = StepDetector()
        for i in range(seconds * 50):
            t = i / 50
            detector.add(0, 0, 1 + strength * math.sin(math.tau * steps_per_second * t), t)
        return detector.count

    def test_walking(self):
        self.assertAlmostEqual(self.walk(2, 0.4), 40, delta=2)

    def test_lying_still(self):
        self.assertEqual(self.walk(2, 0.05), 0)

    def test_sensor_values(self):
        sensor = object.__new__(Bma456)
        sensor.address = 0x18
        sensor.bus = SimpleNamespace(read_i2c_block_data=lambda *_: [0, 0, 0, 0xE0, 0, 0x20])
        self.assertEqual(sensor.read(), (0, -1, 1))


class BreakButton(unittest.TestCase):
    def test_hold_times(self):
        calls = []
        board = Board(Config(button_work=0, button_break=0, led=0, buzzer=0, air_sensor=False, step_sensor=False),
                      None, *(lambda n=n: calls.append(n) for n in ("break", "cancel", "end")))
        for held in (0.2, 2, 3.5, 8):
            with mock.patch("time.monotonic", side_effect=[100, 100 + held]):
                board._down()
                board._up()
        self.assertEqual(calls, ["break", "cancel", "end"])  # 2 seconds: neither, so nothing happens


class Messages(unittest.TestCase):
    def test_failure_does_not_show_the_address(self):
        shown = []
        notify = Notifier("https://example.invalid/secret", shown.append)
        with mock.patch.object(notify, "post", side_effect=OSError("https://example.invalid/secret")):
            notify.send("Hello")
            notify.close()
        self.assertEqual(shown, ["Hello", "Message not sent: OSError"])

    def test_needs_https(self):
        with self.assertRaises(ValueError):
            Notifier("http://example.invalid")


class SecondPi(unittest.TestCase):
    TOKEN = "0123456789abcdef"

    def setUp(self):
        self.session = SimpleNamespace(state="break", remote_steps=0)
        self.server = remote.serve(self.session, threading.Lock(), 0, self.TOKEN, "127.0.0.1")
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def test_steps_arrive(self):
        self.assertEqual(remote.ask(self.url, self.TOKEN, 42), "break")
        self.assertEqual(self.session.remote_steps, 42)

    def test_only_in_the_break(self):
        self.session.state = "work"
        self.assertEqual(remote.ask(self.url, self.TOKEN, 42), "work")
        self.assertEqual(self.session.remote_steps, 0)

    def test_refused(self):
        for token, steps, code in (("wrong", None, 401), ("wrong", 5, 401), (self.TOKEN, -1, 400), (self.TOKEN, "5", 400), (self.TOKEN, True, 400)):
            with self.subTest(token=token, steps=steps), self.assertRaises(urllib.error.HTTPError) as caught:
                remote.ask(self.url, token, steps)
            self.assertEqual(caught.exception.code, code)
            caught.exception.close()
        self.assertEqual(self.session.remote_steps, 0)

    def test_short_token(self):
        with self.assertRaises(ValueError):
            remote.serve(self.session, threading.Lock(), 0, "short")

    def test_follow(self):
        class Stop(Exception): pass
        board, calls = mock.Mock(**{"steps.return_value": 7, "stop_steps.return_value": 9}), []

        def wait(_):
            calls.append(self.session.remote_steps)
            if len(calls) == 2:
                self.session.state = "idle"
            if len(calls) == 3:
                raise Stop
        with self.assertRaises(Stop):
            remote.follow(self.url, self.TOKEN, board, lambda _: None, wait)
        board.start_steps.assert_called_once()
        board.stop_steps.assert_called_once()
        self.assertEqual(calls[1], 7)


try:
    from gpiozero import Device
    from gpiozero.pins.mock import MockFactory
except ImportError:
    Device = None


@unittest.skipUnless(Device, "gpiozero is not installed")
class Gpio(unittest.TestCase):
    def test_parts_on_the_pins(self):
        Device.pin_factory = MockFactory()
        calls, c = [], Config(air_sensor=False, step_sensor=False, cancel_seconds=0.3, end_seconds=5)
        board = Board(c, *(lambda n=n: calls.append(n) for n in ("work", "break", "cancel", "end")))
        self.addCleanup(board.close)
        pin = Device.pin_factory.pin
        for number, held in ((c.button_work, 0.1), (c.button_break, 0.1), (c.button_break, 0.4)):
            pin(number).drive_low()
            time.sleep(held)
            pin(number).drive_high()
            time.sleep(0.1)
        self.assertEqual(calls, ["work", "break", "cancel"])
        board.light(True)
        self.assertTrue(pin(c.led).state)
        board.beep(0.2)
        time.sleep(0.05)
        self.assertTrue(pin(c.buzzer).state)


if __name__ == "__main__":
    unittest.main()
