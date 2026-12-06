"""Define the file layout and wire vocabulary for Lead-worker messages.

``layout`` owns thread paths, identifiers, bounds and allowed values. The
control store uses those paths when a transaction seals a thread.
``aew.engine.coordination_ops`` owns identity checks, replies, references and
message recording. Recording a message leaves the control revision unchanged.

The engine enables messaging through the adopted execution policy.
ADR-0017 describes the message store and its relation to control state.
"""
