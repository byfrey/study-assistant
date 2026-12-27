import unittest

from study_assistant.config import Config
from study_assistant.session import BREAK, IDLE, READY, WORK, Session
from study_assistant.store import Store


class FakeBoard:
    def __init__(self):
        self.air, self.steps, self.lit, self.alarms, self.counting = None, 0, False, 0, False

    def beep(self, seconds): pass
    def alarm(self): self.alarms += 1
    def light(self, on): self.lit = on
    def read_air(self): return self.air
    def start_steps(self): self.counting = True

    def stop_steps(self):
        steps, self.counting = self.steps if self.counting else 0, False
        return steps


class Base(unittest.TestCase):
    def setUp(self):
        self.now, self.messages = 0.0, []
        self.store, self.board = Store(":memory:"), FakeBoard()
        self.addCleanup(self.store.close)
        notify = type("Notify", (), {"send": lambda _, text: self.messages.append(text)})()
        self.session = Session(Config(name="Alex"), self.store, self.board, notify, lambda: self.now)

    def wait(self, minutes):
        self.now += minutes * 60
        self.session.tick()


class Phases(Base):
    def test_full_round(self):
        s = self.session
        self.assertTrue(s.press_work())
        self.wait(29.9)
        self.assertEqual(s.state, WORK)
        self.wait(0.1)
        self.assertEqual(s.state, READY)
        self.board.steps = 640
        self.assertTrue(s.press_break())
        self.wait(10)
        self.assertEqual(s.state, IDLE)
        self.assertIn("640 steps, about 480 m and 32 kcal", self.messages[-1])
        s.press_work()
        self.wait(30)
        report = s.end()
        self.assertEqual((report.work, report.rest, report.breaks, report.steps, report.co2), (3600, 600, 1, 640, None))
        self.assertEqual(self.store._run("SELECT COUNT(*) FROM sessions WHERE ended IS NOT NULL")[1], [(1,)])

    def test_break_must_be_earned(self):
        self.assertFalse(self.session.press_break())
        self.session.press_work()
        self.assertFalse(self.session.press_break())
        self.assertFalse(self.session.press_work())

    def test_cancelled_first_phase_leaves_nothing(self):
        self.board.air = (500, 10)
        self.session.press_work()
        self.wait(5)
        self.assertTrue(self.session.cancel())
        self.assertIsNone(self.session.id)
        for table in ("sessions", "air"):
            self.assertEqual(self.store._run(f"SELECT COUNT(*) FROM {table}")[1], [(0,)])
        self.assertFalse(self.session.cancel())

    def test_cancelled_break_can_be_taken_again(self):
        self.session.press_work()
        self.wait(30)
        self.session.press_break()
        self.wait(3)
        self.session.cancel()
        self.assertEqual(self.session.state, READY)
        self.assertFalse(self.board.counting)
        self.assertTrue(self.session.press_break())

    def test_end_in_the_middle_counts_the_time(self):
        self.session.press_work()
        self.wait(12)
        self.assertEqual(self.session.end().work, 720)
        self.assertIsNone(self.session.end())

    def test_steps_of_a_second_pi(self):
        self.session.press_work()
        self.wait(30)
        self.session.press_break()
        self.session.remote_steps = 300
        self.wait(10)
        self.assertEqual(self.session.end().steps, 300)


class Air(Base):
    def test_levels(self):
        self.session.press_work()
        for co2, lit, alarms, message in ((500, False, 0, "started"), (650, True, 0, "let some air in"), (900, True, 1, "Open a window"), (450, False, 1, "fine again")):
            self.board.air = (co2, 0)
            self.wait(0.1)
            self.assertEqual((self.board.lit, self.board.alarms), (lit, alarms))
            self.assertIn(message, self.messages[-1])

    def test_reminds_every_five_minutes(self):
        self.board.air = (900, 0)
        for _ in range(11):
            self.wait(1)
        self.assertEqual(self.board.alarms, 3)  # minute 1, 6 and 11
        self.assertIsNone(self.session.id)  # warnings work without a session too

    def test_average_in_report(self):
        self.session.press_work()
        for co2 in (400, 500):
            self.board.air = (co2, 0)
            self.wait(1)
        self.assertEqual(self.session.end().co2, 450)


if __name__ == "__main__":
    unittest.main()
