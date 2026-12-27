"""Settings. Everything has a default, config.toml only holds what you want to change."""

import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path


@dataclass
class Config:
    name: str = ""
    work_minutes: float = 30
    break_minutes: float = 10
    # GPIO pins (BCM numbers), 0 = not connected. These are the ports D0 to D3 on a pi-top [4].
    button_work: int = 22
    button_break: int = 24
    led: int = 26
    buzzer: int = 5
    air_sensor: bool = True  # SGP30 on I2C
    step_sensor: bool = True  # BMA456 on I2C
    # Holding the break button
    cancel_seconds: float = 3
    end_seconds: float = 7
    # eCO2 in ppm
    air_warning: int = 600
    air_critical: int = 800
    air_log_seconds: int = 30
    air_remind_minutes: float = 5
    kcal_per_step: float = 0.05
    metres_per_step: float = 0.75
    database: str = "study.db"
    # Phone messages. The webhook is a secret, better set STUDY_WEBHOOK instead.
    webhook: str = ""
    # Second Raspberry Pi that counts steps
    port: int = 0  # 0 = off
    token: str = ""  # or STUDY_TOKEN

    def __post_init__(self):
        if self.work_minutes <= 0 or self.break_minutes <= 0:
            raise ValueError("work_minutes and break_minutes must be above 0")
        if not 0 < self.cancel_seconds < self.end_seconds:
            raise ValueError("cancel_seconds must be above 0 and below end_seconds")
        if self.air_warning >= self.air_critical:
            raise ValueError("air_warning must be below air_critical")
        pins = [p for p in (self.button_work, self.button_break, self.led, self.buzzer) if p]
        if len(pins) != len(set(pins)):
            raise ValueError("two parts share the same GPIO pin")


def load(path=None, env=os.environ):
    """path: file that must exist. Without it config.toml is used if there is one."""
    file = Path(path or "config.toml")
    values = tomllib.loads(file.read_text(encoding="utf-8")) if path or file.exists() else {}
    unknown = set(values) - {f.name for f in fields(Config)}
    if unknown:
        raise ValueError(f"unknown settings in {file}: {', '.join(sorted(unknown))}")
    for key in ("webhook", "token"):
        if env.get(f"STUDY_{key.upper()}"):
            values[key] = env[f"STUDY_{key.upper()}"]
    return Config(**values)
