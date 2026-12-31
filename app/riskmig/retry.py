"""Bounded retry with exponential backoff for infrastructure calls.

Connecting to Postgres or Redis at container start races the health
checks of those services, so connection attempts retry a small number
of times. The policy is deliberately tiny and deterministic: fixed
attempt count, doubling delay, no jitter, so behavior is testable.
"""
import time


class RetryPolicy:
    def __init__(self, attempts=5, base_delay_s=0.2, max_delay_s=2.0):
        if attempts < 1:
            raise ValueError("attempts must be positive")
        self.attempts = attempts
        self.base_delay_s = base_delay_s
        self.max_delay_s = max_delay_s

    def delays(self):
        delay = self.base_delay_s
        for _ in range(self.attempts - 1):
            yield min(delay, self.max_delay_s)
            delay *= 2


def call_with_retry(fn, policy=None, sleep=time.sleep):
    policy = policy or RetryPolicy()
    delays = list(policy.delays())
    last_error = None
    for attempt in range(policy.attempts):
        try:
            return fn()
        except Exception as exc:  # connection layer decides retryability
            last_error = exc
            if attempt < len(delays):
                sleep(delays[attempt])
    raise last_error
