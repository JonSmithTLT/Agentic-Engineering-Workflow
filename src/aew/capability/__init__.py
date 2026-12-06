"""Resolve role capabilities to tools installed on the host.

``records`` declares providers and the capabilities they supply. ``payload``
verifies their pinned files, and ``status`` reports whether a provider can be
used on this host. ``store`` keeps the host's registry and payloads outside
individual projects. ``ops`` serves the CLI and operator endpoint. ``bind``
exposes available tools read-only to contained runs.

The harness chooses how a run sees the selected tools. Changes to the host's
registry go through the operator's command path.
"""
