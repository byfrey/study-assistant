import argparse
import sys
import threading
import time

from . import config as settings
from . import remote
from .board import Board, SimulatedBoard
from .notify import Notifier
from .session import Session
from .store import Store

KEYS = "w = work, b = break, c = cancel, e = end session, a = open the window, q = quit"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="study_assistant", description=__doc__ or "Study timer for the Raspberry Pi")
    parser.add_argument("--config", help="settings file (default: config.toml, if there is one)")
    parser.add_argument("--simulate", action="store_true", help="no Raspberry Pi needed, the keyboard is the button")
    parser.add_argument("--fast", action="store_true", help="one minute takes one second, good for a first try")
    parser.add_argument("--follow", metavar="URL", help="second Raspberry Pi: count steps for the one at this address")
    args = parser.parse_args(argv)
    try:
        config = settings.load(args.config)
        if args.follow:
            return follower(config, args.follow)
        run(config, args)
    except (ValueError, OSError) as error:
        sys.exit(f"Error: {error}")
    except KeyboardInterrupt:
        print()


def follower(config, url):
    config.led = config.buzzer = config.button_work = config.button_break = 0
    config.air_sensor = False
    board = Board(config)
    if not board.motion:
        sys.exit("The second Raspberry Pi needs a step sensor.")
    remote.follow(url, config.token, board)


def run(config, args):
    clock = (lambda: time.monotonic() * 60) if args.fast else time.monotonic
    lock = threading.RLock()  # button, clock and network never change the session at the same time
    store, notify = Store(":memory:" if args.simulate else config.database), Notifier("" if args.simulate else config.webhook)

    def locked(action):
        def call():
            with lock:
                return getattr(session, action)()
        return call

    buttons = [locked(name) for name in ("press_work", "press_break", "cancel", "end")]
    board = SimulatedBoard(clock) if args.simulate else Board(config, *buttons)
    session = Session(config, store, board, notify, clock)
    server = remote.serve(session, lock, config.port, config.token) if config.port else None
    stop = threading.Event()

    def ticker():
        while not stop.wait(1 / 60 if args.fast else 1):
            with lock:
                session.tick()

    thread = threading.Thread(target=ticker, daemon=True)
    thread.start()
    try:
        if args.simulate:
            keyboard(dict(zip("wbce", buttons)), board, session)
        else:
            if not board.work:
                raise ValueError("without a work button nothing can start. Try --simulate")
            print("Ready. Press the work button to start, Ctrl+C to stop.")
            while thread.is_alive():
                thread.join(1)
            sys.exit("The timer stopped because of the error above.")
    finally:
        stop.set()
        thread.join(2)
        if server:
            server.shutdown()
        with lock:
            session.end()
        board.light(False)
        notify.close()
        time.sleep(0 if args.simulate else 2)  # let the last beep finish
        board.close()
        store.close()


def keyboard(actions, board, session):
    print(KEYS)
    for line in sys.stdin:
        key = line.strip().lower()[:1]
        if key == "q":
            return
        if key == "a":
            board.air_out()
        elif key in actions:
            if not actions[key]():
                print("Not possible right now.")
        else:
            print(KEYS)
        print(f"> {session.state}" + (f", {session.remaining / 60:.0f} min left" if session.remaining else ""))


if __name__ == "__main__":
    main()
