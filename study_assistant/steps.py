"""Counts steps from acceleration: a step is a short peak above the running average."""

from collections import deque


class StepDetector:
    THRESHOLD = 0.12  # g above the average
    PAUSE = 0.35  # seconds between two steps

    def __init__(self):
        self.count, self.peak, self.last = 0, False, float("-inf")
        self.recent, self.average = deque(maxlen=5), deque(maxlen=100)

    def add(self, x, y, z, now):
        size = (x * x + y * y + z * z) ** 0.5
        self.average.append(size)
        self.recent.append(size)
        above = sum(self.recent) / len(self.recent) - sum(self.average) / len(self.average)
        if above > self.THRESHOLD:
            self.peak = True
        elif self.peak and above < self.THRESHOLD * 0.3:
            if now - self.last > self.PAUSE:
                self.count += 1
                self.last = now
            self.peak = False
        return self.count
