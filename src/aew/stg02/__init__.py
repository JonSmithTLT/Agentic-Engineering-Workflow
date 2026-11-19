"""Serve the operator's continuation workflow over the adopted read and command contracts.

``adopted`` loads the pinned contract files. ``reads`` projects waiting work,
run details, continuation state and owner operations. ``commands`` routes a
typed continuation request through its authorization and owner checks.
``world`` supplies separately labelled fixture facts. Live views mark unavailable
owner records explicitly. ``server`` binds the HTTP routes to these components.

The same contract shapes apply to live and fixture responses. The dashboard
has its own HTTP API.
"""
