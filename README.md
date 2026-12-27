# Study Assistant

A study timer for the Raspberry Pi. It starts work phases and breaks at the push of a button, tells you when to open a window and counts your steps in the break.

You can try it on any computer, without a Raspberry Pi:

```bash
python3 -m study_assistant --simulate --fast
```

The keyboard is the button and one minute takes one second. Type `w` and Enter to start.

## How it works

| Button | Action |
|---|---|
| Work, short press | Start a work phase (30 minutes) |
| Break, short press | Start a break (10 minutes), once a work phase is done |
| Break, hold 3 seconds | Cancel the running phase |
| Break, hold 7 seconds | End the session and show the report |

- **Air:** the LED lights up when the air gets bad, the buzzer goes off when it gets worse. You get a reminder every five minutes until it is better.
- **Steps:** the step sensor counts during breaks.
- **Report:** work, breaks, steps and average air of the session.

All data stays on the Raspberry Pi, in one SQLite file.

## Build it

You need Python 3.11 or newer and any Raspberry Pi with GPIO pins. Leave out parts you don't have, the rest still works.

| Part | Connection |
|---|---|
| Work button | GPIO 22 and ground |
| Break button | GPIO 24 and ground |
| LED with resistor | GPIO 26 |
| Active buzzer | GPIO 5 |
| Air sensor SGP30 | I2C |
| Step sensor BMA456 | I2C |

On a pi-top [4] these are the ports D0 to D3 and an I2C port, so nothing needs to be changed.

```bash
sudo raspi-config nonint do_i2c 0
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml
.venv/bin/python -m study_assistant
```

Pins, times and limits are set in `config.toml`.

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

No Raspberry Pi needed. With `gpiozero` installed, the buttons, LED and buzzer are tested on simulated pins too.

This started as a school project with two pi-tops and a cloud database. This version runs on a single Raspberry Pi and needs no account.
