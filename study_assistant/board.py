"""The parts on the desk. `Board` talks to a real Raspberry Pi, `SimulatedBoard` needs none.

A part that is missing or broken is switched off with a message, the rest keeps working.
"""

import math
import threading
import time

from .steps import StepDetector


class SimulatedBoard:
    """Made-up values: the air gets worse until you press `a`, breaks have about 100 steps a minute."""

    def __init__(self, clock=time.monotonic, show=print):
        self.clock, self.show = clock, show
        self.aired, self.walk = clock(), None

    def beep(self, seconds):
        self.show(f"  [buzzer] {seconds:g} s")

    def alarm(self):
        self.show("  [buzzer] alarm")

    def light(self, on):
        self.show(f"  [led] {'on' if on else 'off'}")

    def air_out(self):
        self.aired = self.clock()

    def read_air(self):
        t = (self.clock() - self.aired) / 60
        return round(420 + 15 * t + 10 * math.sin(t)), round(20 + 2 * t)

    def start_steps(self):
        self.walk = self.clock()

    def stop_steps(self):
        steps = 0 if self.walk is None else int((self.clock() - self.walk) * 100 / 60)
        self.walk = None
        return steps

    def close(self):
        pass


class Board:
    def __init__(self, config, on_work=None, on_break=None, on_cancel=None, on_end=None):
        self.config = config
        self.on_break, self.on_cancel, self.on_end = on_break, on_cancel, on_end
        self.pressed = None
        self.lock, self.parts = threading.Lock(), []
        self.led = self._part("led", config.led, lambda g, pin: g.LED(pin))
        self.buzzer = self._part("buzzer", config.buzzer, lambda g, pin: g.Buzzer(pin))
        self.work = self._part("work button", config.button_work, lambda g, pin: g.Button(pin, bounce_time=0.05))
        self.rest = self._part("break button", config.button_break, lambda g, pin: g.Button(pin, bounce_time=0.05))
        if self.work and on_work:
            self.work.when_pressed = on_work
        if self.rest:
            self.rest.when_pressed, self.rest.when_released = self._down, self._up
        self.air = self._sensor("air sensor (SGP30)", Sgp30) if config.air_sensor else None
        self.motion = self._sensor("step sensor (BMA456)", Bma456) if config.step_sensor else None
        self.counter = None

    def _part(self, name, pin, make):
        if not pin:
            return None
        try:
            import gpiozero
            part = make(gpiozero, pin)
        except Exception as error:  # gpiozero raises many kinds: no library, no pin, pin in use
            print(f"No {name}: {error}")
            return None
        self.parts.append(part)
        return part

    @staticmethod
    def _sensor(name, make):
        try:
            return make()
        except Exception as error:
            print(f"No {name}: {error}")
            return None

    # ---- break button: short, 3 seconds, 7 seconds

    def _down(self):
        self.pressed = time.monotonic()

    def _up(self):
        if self.pressed is None:
            return
        held, self.pressed = time.monotonic() - self.pressed, None
        action = (self.on_end if held >= self.config.end_seconds else self.on_cancel if held >= self.config.cancel_seconds
                  else self.on_break if held < 1 else None)
        if action:
            action()

    # ---- signals

    def beep(self, seconds):
        if self.buzzer:
            self.buzzer.beep(on_time=seconds, off_time=0.1, n=1)  # runs in the background

    def alarm(self):
        if self.buzzer:
            self.buzzer.beep(on_time=0.2, off_time=0.3, n=5)

    def light(self, on):
        if self.led:
            (self.led.on if on else self.led.off)()

    # ---- sensors

    def read_air(self):
        try:
            return self.air.read() if self.air else None
        except OSError:  # a loose cable: skip this second
            return None

    def start_steps(self):
        self.stop_steps()
        if self.motion:
            self.counter = StepCounter(self.motion)

    def steps(self):
        return self.counter.detector.count if self.counter else 0

    def stop_steps(self):
        counter, self.counter = self.counter, None
        return counter.stop() if counter else 0

    def close(self):
        self.stop_steps()
        for part in self.parts:
            part.close()


class Sgp30:
    """Air quality. The chip estimates CO2 from other gases (eCO2), it does not measure it."""

    def __init__(self):
        import adafruit_sgp30
        import board
        self.chip = adafruit_sgp30.Adafruit_SGP30(board.I2C())
        self.chip.iaq_init()

    def read(self):
        co2, tvoc = self.chip.iaq_measure()
        return co2, tvoc


class Bma456:
    """Acceleration in g, range ±4 g."""

    def __init__(self):
        from smbus2 import SMBus
        self.bus = SMBus(1)
        for self.address in (0x18, 0x19):
            try:
                if self.bus.read_byte_data(self.address, 0x00) == 0x16:
                    break
            except OSError:
                continue
        else:
            raise OSError("not found on I2C")
        # reset, no power saving, sensor on, 100 Hz, ±4 g
        for register, value, wait in ((0x7E, 0xB6, 0.1), (0x7C, 0x00, 0.05), (0x7D, 0x04, 0.05), (0x40, 0xA8, 0.02), (0x41, 0x01, 0.05)):
            self.bus.write_byte_data(self.address, register, value)
            time.sleep(wait)

    def read(self):
        data = bytes(self.bus.read_i2c_block_data(self.address, 0x12, 6))
        return tuple(int.from_bytes(data[i:i + 2], "little", signed=True) * 4 / 32768 for i in (0, 2, 4))


class StepCounter:
    def __init__(self, sensor):
        self.sensor, self.detector, self.done = sensor, StepDetector(), threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self):
        while not self.done.wait(0.02):
            try:
                self.detector.add(*self.sensor.read(), time.monotonic())
            except OSError:
                self.done.wait(0.1)

    def stop(self):
        self.done.set()
        self.thread.join(timeout=1)
        return self.detector.count
