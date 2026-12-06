"""Parse ``aew`` commands and present their results at the terminal.

``main`` assembles the parser and chooses the output format. Command modules
register arguments and translate names, flags and input files into calls to
the engine, operator endpoint, or typed Lead surface. ``credentials``
resolves credentials for the selected command. The engine checks their
authority alongside the expected revision when applying a change.

``python -m aew`` and the installed ``aew`` executable use the same parser.
Commands that support JSON use it to expose the result of the same operation
that the human-readable output describes.
"""
