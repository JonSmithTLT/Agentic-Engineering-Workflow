The OpenCode 2.4.5 bump moves the pin before this row's re-read was done, so the re-read is now owed at v2.4.5. On the
2.4.5 binary, 5 of `live-usage-2.0.18.json`'s 20 bundled-code identifiers are found (2.2.6: 2), so
`usage.live_citations` is still skipped as not comparable. `usage-2.4.5-openai.json` is measured, and its stored tokens
equal 2.2.6's case for case. Its `source` is still the v2.0.18 tag's, carried. Zen is not declared for 2.4.5
(`adapter.OpenCodeAdapter.token_semantics`). Its Responses route was measured disjoint on 2.2.6 by a live turn through
the relay (`usage-2.2.6-opencode-responses.json`), and needs the same live turn on 2.4.5 before it is declared; until
then a Zen run's usage reads `unknown` and is not priced. That live turn needs a key and the relay, so it runs on the
Rocky 8 VM.
