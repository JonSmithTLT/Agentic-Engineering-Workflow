"""Describe the records and inputs that a Lead or worker can use.

``manifest`` reads the project manifest. ``records`` validates plans and
work-unit records, and ``evidence`` reads and validates submitted reports.
``context`` assembles the manifest, plan, role instructions and selected
sources into context packs. ``render`` formats records and derived views
for people. ``discovery`` finds candidate authority documents during project setup.

The engine chooses which sources a run receives and stores and accepts its
evidence. The Knowledge Contract governs how those records are identified
and used.
"""
