**The plan login's upstream moved to OpenAI's API (2026-12-05).** OpenCode 2.2.6's "Sign in with ChatGPT" is a token
sharing sign-in whose token goes to `https://api.openai.com/v1`. The relay still sent it to the ChatGPT Codex backend,
which answered every Lead request 401 on the Rocky VM. The fix and its evidence are ADR-0009's 2026-12-05 amendment.
Three follow-ons are left on this row:

- **Measure the uncompressed-body limit.** Through the relay, OpenCode sends plan-login bodies uncompressed: its plugin
  turns zstd on only when no `baseURL` is configured. The plugin's comment says ChatGPT sign-in rejects uncompressed
  bodies over about 1 MiB. Settled by a long Lead session on a real plan login, or by a relay that can carry zstd.
- **Remove the inert account header.** `login.LOGIN_HEADERS`'s `chatgpt-account-id` belonged to 2.0.18's route. A token
  sharing login stores no account id. Remove the header and the qualification's `accountID` seed
  (`tools/harness_qualify/worker_plan.py`) together.
- **Confirm `aew doctor`'s models row.** At 2.2.6 the plugin defines its models listing at `/v1/models` but never calls
  it. A live run decides whether that row passes on a working plan login; a Lead model call is the deciding check.
- **Match the doctor row to the Lead's start line.** The quick check of 2026-12-05 found that `doctor_relay.lead_rows`
  reports a stored login of an earlier sign-in as "log in again" even when an upstream override
  (`containment.network.upstreams.<provider>`) is what keeps it from being relayed. Skip those providers, or reuse the
  start line's own verdict. Cover the row on the main and store-error paths with a test as well.
