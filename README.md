# Study Assistant

A study timer for the **pi-top [4]** with an air sensor and a step sensor. It sits on your desk and makes sure that you take real breaks.

> **Hardware required:** a pi-top [4], two buttons, an LED, a buzzer, an SGP30 air sensor and a BMA456 step sensor. See [Build it](#build-it). Only the [simulation](#try-it-without-the-hardware) runs without them.

## What it is for

When you study for hours, you forget the time, the air gets stale and you hardly move. Study Assistant takes care of all three:

- **Time:** it splits your study time into work phases and breaks. A break only starts after a finished work phase.
- **Air:** it measures the air in the room and tells you when to open a window.
- **Movement:** it counts your steps in the break, so you get up from the desk.

At the end you get a report with your work time, breaks, steps and average air.

## How to use it

1. Start the program on the pi-top. It says `Ready` and waits for you.
2. Press the **work button** and start studying. The phase takes 30 minutes.
3. A long beep means the phase is done. Press the **break button**.
4. Take the pi-top with you and walk around, it counts your steps for 10 minutes. If it should stay on the desk, use [a second one](#a-second-raspberry-pi-for-the-break).
5. A short beep ends the break. Press the work button for the next phase.
6. Done for today? Hold the break button for 7 seconds to see the report.

If the **LED** lights up at any time, open a window. If the air gets worse, the **buzzer** goes off too. You get a reminder every five minutes until it is better.

| Button | Action |
|---|---|
| Work, short press | Start a work phase |
| Break, short press | Start a break, once a work phase is done |
| Break, hold 3 seconds | Cancel the running phase |
| Break, hold 7 seconds | End the session and show the report |

All data stays on the pi-top, in one SQLite file.

## Try it without the hardware

You can run the simulation on any computer with Python 3.11 or newer:

```bash
python3 -m study_assistant --simulate --fast
```

The keyboard is the button and one minute takes one second. Type `w` and Enter to start.

## Build it

You need a pi-top [4] with Python 3.11 or newer and these parts:

| Part | What it does | Port on the pi-top [4] | GPIO |
|---|---|---|---|
| Work button | starts a work phase | D0 | 22 |
| Break button | starts a break, cancels, ends the session | D1 | 24 |
| LED | shows bad air | D2 | 26 |
| Active buzzer | signals phases and very bad air | D3 | 5 |
| Air sensor SGP30 | measures the air | I2C | |
| Step sensor BMA456 | counts steps in the break | I2C | |

```bash
sudo raspi-config nonint do_i2c 0
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml
.venv/bin/python -m study_assistant
```

Pins, times and limits are set in `config.toml`. If a sensor is missing or broken, the program says so at the start and runs without it.

### Messages on your phone

Create a webhook in a Discord channel and start with `STUDY_WEBHOOK=https://…` set. Keep the address secret.

### A second Raspberry Pi for the break

If the first one stays on your desk, a second one can count the steps.

1. Choose a token with at least 16 characters and set it as `STUDY_TOKEN` on both.
2. Set `port = 8765` in `config.toml` on the first one.
3. Start the second one with `python -m study_assistant --follow http://<address of the first>:8765`.

The connection is not encrypted, so use it in your home network only.

## Good to know

- The SGP30 estimates CO2 from other gases (eCO2). It is good for "time to open a window", not for exact values.
- Steps, distance and calories are rough estimates.

## Tests

```bash
python3 -m unittest
```

No hardware needed. With `gpiozero` installed, the buttons, LED and buzzer are tested on simulated pins too.

This started as a school project with two pi-tops and a cloud database. This version runs on a single pi-top and needs no account.
