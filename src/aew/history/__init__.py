"""Store immutable records of finished work and index them for later reads.

``manifest`` defines the ordered, hash-linked manifest and its segments.
``store`` reads and verifies the records pinned by that manifest, and
prepares appends inside the engine's control-store transaction.
``index`` builds a disposable SQLite lookup index under ``local/``.

The engine decides which records to archive. The manifest remains the
authority for record identity when the derived index is stale.
"""
