import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_calls=30, window=10.0, max_denials=5):
        self.max_calls = max_calls
        self.window = window
        self.max_denials = max_denials
        self.calls = defaultdict(deque)
        self.denials = defaultdict(deque)

    def _trim(self, q, now):
        while q and now - q[0] > self.window:
            q.popleft()

    def allow(self, token_id):
        now = time.time()
        d = self.denials[token_id]
        self._trim(d, now)
        if len(d) >= self.max_denials:
            return False, "locked_out"
        q = self.calls[token_id]
        self._trim(q, now)
        if len(q) >= self.max_calls:
            return False, "rate_limited"
        q.append(now)
        return True, "ok"

    def record_denial(self, token_id):
        self.denials[token_id].append(time.time())


if __name__ == "__main__":
    rl = RateLimiter(max_calls=5, window=10, max_denials=3)
    print([rl.allow("tok-a")[1] for _ in range(7)])
