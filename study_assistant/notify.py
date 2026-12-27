"""Messages: always in the terminal, and on the phone if a webhook is set."""

import json
import queue
import threading
import urllib.request


class Notifier:
    """webhook: any address that accepts {"content": "text"}, for example a Discord webhook."""

    def __init__(self, webhook="", show=print):
        self.webhook, self.show, self.queue = webhook, show, queue.Queue()
        if webhook:
            if not webhook.startswith("https://"):
                raise ValueError("the webhook must start with https://")
            threading.Thread(target=self._loop, daemon=True).start()

    def send(self, text):
        self.show(text)
        if self.webhook:
            self.queue.put(text)  # sent in the background, so a slow network never stops the timer

    def _loop(self):
        while True:
            text = self.queue.get()
            try:
                self.post(text)
            except (OSError, ValueError) as error:
                self.show(f"Message not sent: {type(error).__name__}")  # the error text could contain the address
            finally:
                self.queue.task_done()

    def post(self, text):
        body = json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode()
        request = urllib.request.Request(self.webhook, body, {"Content-Type": "application/json", "User-Agent": "study-assistant"})
        urllib.request.urlopen(request, timeout=10).close()

    def close(self, wait=5):
        """Give the last message a moment to leave."""
        waiter = threading.Thread(target=self.queue.join, daemon=True)
        waiter.start()
        waiter.join(wait if self.webhook else 0)
