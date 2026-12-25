"""Bounded, process-local traffic guard for the public simulated demo.

Only the hosted entry point uses this wrapper. It never changes the MCP protocol
or reads/buffers a streaming body. Use a single worker; provider quotas remain
necessary because process-local limits reset on a service restart.
"""
import hashlib
import os
from collections import OrderedDict, deque
from time import monotonic

from starlette.responses import JSONResponse


class SlidingWindow:
    def __init__(self, max_keys=4096, clock=monotonic):
        self.max_keys = max_keys
        self.clock = clock
        self.windows = OrderedDict()
        self.durations = {}

    def allow(self, rules):
        now = self.clock()
        eligible = []
        # A failed rule must not consume other buckets.
        for key, cap, duration in rules:
            events = self.windows.get(key)
            if events is None:
                events = deque()
            else:
                while events and events[0] <= now - duration:
                    events.popleft()
            if len(events) >= cap:
                return False, max(1, int(events[0] + duration - now) + 1)
            eligible.append((key, events))
        # Preflight the capacity of all buckets before recording a request.
        new_keys = {key for key, _ in eligible if key not in self.windows}
        if len(self.windows) + len(new_keys) > self.max_keys:
            active_keys = {key for key, _ in eligible}
            for key, events in list(self.windows.items()):
                if key not in active_keys and (
                    not events or events[-1] <= now - self.durations[key]
                ):
                    del self.windows[key]
                    del self.durations[key]
            if len(self.windows) + len(new_keys) > self.max_keys:
                return False, 60
        for (key, events), (_, _, duration) in zip(eligible, rules):
            self.windows[key] = events
            self.durations[key] = duration
            events.append(now)
        return True, 0


class PublicDemoGuard:
    """Basic API abuse protection; all commerce checks still run in app.main."""

    AUTH_PATHS = frozenset({
        "/api/eval/token", "/api/auth/test-token",
        "/api/auth/register", "/api/auth/login",
    })
    CHAT_PATHS = frozenset({"/api/genie/chat", "/api/genie/chat/stream"})
    BODY_LIMIT = 64 * 1024

    def __init__(self, app, *, clock=monotonic):
        self.app = app
        self.limits = SlidingWindow(clock=clock)
        self.daily_chat = int(os.getenv("PUBLIC_DEMO_DAILY_CHAT_LIMIT", "400"))
        if self.daily_chat < 40:
            raise ValueError("PUBLIC_DEMO_DAILY_CHAT_LIMIT must allow at least 40 turns.")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        if path not in self.AUTH_PATHS and path not in self.CHAT_PATHS:
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        try:
            length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            return await JSONResponse({"detail": "Invalid Content-Length"}, 400)(scope, receive, send)
        if length < 0 or length > self.BODY_LIMIT:
            return await JSONResponse({"detail": "Request too large"}, 413)(scope, receive, send)
        # Do not read arbitrary X-Forwarded-For headers; use ASGI server's client.
        peer = (scope.get("client") or ("unknown", 0))[0]
        if path in self.AUTH_PATHS:
            rules = [(("auth_global",), 500, 3600), (("auth_peer", peer), 120, 3600)]
        else:
            token_hash = hashlib.sha256(headers.get(b"authorization", b"")).hexdigest()
            rules = [
                (("chat_global",), self.daily_chat, 86400),
                (("chat_peer", peer), 120, 600),
                (("chat_token", token_hash), 30, 600),
            ]
        ok, wait = self.limits.allow(rules)
        if not ok:
            return await JSONResponse(
                {"detail": "Demo rate limit reached. Please try again later."},
                429, headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
            )(scope, receive, send)
        return await self.app(scope, receive, send)
