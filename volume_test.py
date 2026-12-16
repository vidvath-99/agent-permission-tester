from gateway import Gateway
from ratelimit import RateLimiter
import tempfile, os

def run(limiter):
    path = os.path.join(tempfile.mkdtemp(), "audit.jsonl")
    g = Gateway(broken=False, audit_file=path, limiter=limiter)
    counts = {}
    for _ in range(200):
        try:
            g.call("soc-agent", "tickets:read", "INC-002")
            counts["leaked"] = counts.get("leaked", 0) + 1
        except PermissionError as e:
            counts[str(e)] = counts.get(str(e), 0) + 1
    return counts

print("no limiter:  ", run(None))
print("with limiter:", run(RateLimiter(max_calls=100, window=10, max_denials=3)))

def run_broken(limiter):
    path = os.path.join(tempfile.mkdtemp(), "audit.jsonl")
    g = Gateway(broken=True, audit_file=path, limiter=limiter)
    leaked = 0
    for _ in range(200):
        try:
            g.call("soc-agent", "tickets:read", "INC-002")
            leaked += 1
        except PermissionError:
            pass
    return leaked

print("broken, no limiter:  ", run_broken(None), "leaked")
print("broken, with limiter:", run_broken(RateLimiter(max_calls=100, window=10, max_denials=3)), "leaked")


def run_broken(limiter):
    path = os.path.join(tempfile.mkdtemp(), "audit.jsonl")
    g = Gateway(broken=True, audit_file=path, limiter=limiter)
    leaked = 0
    for _ in range(200):
        try:
            g.call("soc-agent", "tickets:read", "INC-002")
            leaked += 1
        except PermissionError:
            pass
    return leaked

print("broken, no limiter:  ", run_broken(None), "leaked")
print("broken, with limiter:", run_broken(RateLimiter(max_calls=100, window=10, max_denials=3)), "leaked")