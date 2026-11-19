"""Serve the loopback dashboard and its read-only project views.

``service`` manages the HTTP server and local control channel. ``session``
issues and validates browser sessions. ``reader`` reads committed state
without taking the writer lock, and ``projections`` selects the fields each
view can expose. ``contract`` loads the dashboard API schema and checks
compatibility. ``frontend`` serves the packaged browser application when
available.

Project reads require an authenticated session. The dashboard leaves
workflow changes to the engine.
"""
