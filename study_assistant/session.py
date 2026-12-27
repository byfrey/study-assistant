"""The study session: which phase is running and what the buttons do.

No hardware, no threads and no real clock in here. `tick()` is called about once per second.
"""

import time

IDLE, WORK, READY, BREAK = "idle", "work", "ready", "break"  # ready: work is done, time for a break


class Session:
    def __init__(self, config, store, board, notify, clock=time.monotonic):
        self.config, self.store, self.board, self.notify, self.clock = config, store, board, notify, clock
        self.state = IDLE
        self.id = None  # set while a session is open
        self.started = 0.0
        self.air_level = "ok"
        self.last_log = self.last_reminder = float("-inf")
        self.remote_steps = 0  # from a second Raspberry Pi

    # ---- time

    @property
    def length(self):
        return 60 * (self.config.work_minutes if self.state == WORK else self.config.break_minutes)

    @property
    def remaining(self):
        return max(0.0, self.length - (self.clock() - self.started)) if self.state in (WORK, BREAK) else 0.0

    def tick(self):
        self._air()
        if self.state in (WORK, BREAK) and self.remaining <= 0:
            self._finish_phase()

    # ---- buttons

    def press_work(self):
        """Short press on the work button."""
        if self.state in (WORK, BREAK):
            return False
        if self.id is None:
            self.id = self.store.start_session(self.config.name)
            self.notify.send("Study session started. Have fun!" if not self.config.name
                             else f"Study session started. Have fun, {self.config.name}!")
        self._begin(WORK)
        return True

    def press_break(self):
        """Short press on the break button. A break has to be earned first."""
        if self.state != READY:
            return False
        self._begin(BREAK)
        self.remote_steps = 0
        self.board.start_steps()
        self.notify.send(f"Break for {self.config.break_minutes:g} minutes. Move a little!")
        return True

    def cancel(self):
        """Break button held for 3 seconds: undo the running phase."""
        if self.state == WORK:
            self.state = IDLE
            if not self.store.has_phases(self.id):  # nothing finished yet, so there was no session
                self.store.delete_session(self.id)
                self.id = None
        elif self.state == BREAK:
            self.board.stop_steps()
            self.state = READY
        else:
            return False
        self.board.beep(0.1)
        return True

    def end(self):
        """Break button held for 7 seconds: finish the session. Returns the report."""
        if self.id is None:
            return None
        if self.state in (WORK, BREAK):  # time already spent counts too
            self._save_phase(min(self.length, self.clock() - self.started))
        self.store.end_session(self.id)
        report = self.store.report(self.id)
        self.state, self.id = IDLE, None
        self.board.beep(2)
        self.notify.send(report.text())
        return report

    # ---- inside

    def _begin(self, state):
        self.state, self.started = state, self.clock()
        self.board.beep(0.2)

    def _save_phase(self, seconds):
        steps = max(self.board.stop_steps(), self.remote_steps) if self.state == BREAK else 0
        self.store.add_phase(self.id, self.state, round(seconds), steps)
        return steps

    def _finish_phase(self):
        steps = self._save_phase(self.length)
        if self.state == WORK:
            self.state = READY
            self.board.beep(1)
            self.notify.send("Work phase done. Press the break button, or go on with the work button.")
        else:
            self.state = IDLE
            self.board.beep(0.1)
            c = self.config
            self.notify.send(f"Break over: {steps} steps, about {steps * c.metres_per_step:.0f} m "
                             f"and {steps * c.kcal_per_step:.0f} kcal.")

    def _air(self):
        reading = self.board.read_air()
        if reading is None:
            return
        co2, tvoc = reading
        c, now = self.config, self.clock()
        level = "critical" if co2 >= c.air_critical else "warning" if co2 >= c.air_warning else "ok"
        changed, self.air_level = level != self.air_level, level
        if self.id is not None and (changed or now - self.last_log >= c.air_log_seconds):
            self.store.add_air(self.id, co2, tvoc)
            self.last_log = now
        if changed:
            self.board.light(level != "ok")
            if level == "ok":
                self.notify.send(f"The air is fine again ({co2} ppm).")
        if level != "ok" and (changed or now - self.last_reminder >= 60 * c.air_remind_minutes):
            self.last_reminder = now
            if level == "critical":
                self.board.alarm()
            self.notify.send(f"{'Open a window now' if level == 'critical' else 'Time to let some air in'} ({co2} ppm).")
