"""Serve the loopback dashboard and its read-only project views.

``service`` manages the HTTP server and local control channel. ``session``
issues and validates browser sessions. ``reader`` reads committed state
without taking the writer lock, and ``projections`` selects the fields each
view can expose. ``contract`` loads the dashboard API schema and checks
compatibility. ``frontend`` serves the packaged browser application when
available.

Project reads require an authenticated session. The browser exchanges a
one-time URL for an ``HttpOnly`` cookie. The server keeps the session in
memory, so the session ends when the server stops. The dashboard leaves
workflow changes to the engine.
"""
