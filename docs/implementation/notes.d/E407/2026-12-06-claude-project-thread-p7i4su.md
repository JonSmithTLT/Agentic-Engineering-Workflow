**The designer's ruling of 2026-12-06 (revision 3, signed) is recorded here; it is the hold's answer.** Its record
in this repository is ADR-0017's amendment of 2026-12-06 to D8, and this note. By area:

- **Worker messages hold.** The wait binding follows the call's events, so a wait whose call ended returns with no
  delivery, and `MAX_WAIT_S` (88 s) still fits 2.4.5 (default 120.01 s, safe maximum 89 s). Two residuals are accepted
  and recorded in ADR-0017's amendment of 2026-12-06 to D8: **R1**, a reply sent within the event stream's latency
  between the timeout and its end frame; **R2**, a backgrounded command's `aew message wait` binding to an unrelated
  open call.
- **The Lead's shell-carried waits and reads were a defect, fixed in this pull request.** A result that came after the
  shell call ended went to a client the Lead no longer read and was still recorded as told. Every Lead wait is now
  capped (`aew.harness.lead_wait`): within `lead.wake_route_wait_s` (60 s) where wakes post, with the step to end the
  turn, else 88 s with the step to wait again, counted in the Lead telemetry; a relayed read is bounded by the Lead's
  call in wall time, and its broker records no receipt for a send after the call may have ended. **R3**, accepted: a
  Lead that gives the wait a shorter shell timeout, or chains a command before it, can still lose a receipt; the
  Lead's text says not to, and binding a Lead read's receipt to its own call is the follow-up ranked first.
- **Worker evidence fails closed on fingerprinted inputs.** **R4**, accepted: a write outside the fingerprint (ignored
  or excluded paths) during a check is not seen; the worker preamble now says a timed-out command keeps running.
- **Process ownership and a background job's wake** are measured before the pin merges: the qualifier's legs 1 to 3
  on the operator's Linux VM. The designer rules again on anything they show beyond the ruling.
- **Windows:** the operator's decision of 2026-12-06 sets no Windows condition on the pin.
- **The Lead's commands that change state:** the guide's steps section says a timed-out command may still complete,
  and to read the state before running one again.

Follow-up rows, none blocking: R3 (ranked first, E421), R2 (E422), R1 (E423), attribution of a write after a run's end
(E424), the `check_run` diagnostic's wording (E425), the Lead's state-changing commands with no guard (E426), and the
uncontained escape if leg 2b shows one (E427, conditional).

Three residuals of the Lead's cap, each harming only the Lead's own wake: the MCP transport keeps its own bound where no
wake posts because its one launcher, the OpenCode Lead projection, sets `timeout.execution`, so an MCP client the
operator wires up by hand gets no cap there; and `lead.tool`'s `ingress` is the client's own word, so a Lead shell that
calls the bridge itself declaring `mcp` gets the MCP transport's bound on a call its shell carries; and
`aew harness wait` takes the broker's `--cap` and `--lowered-from` in a process whose environment says it is the
broker's relayed child, read from the environment only, so a process that sets those variables can pass them too.
The wait is cut to its route's own cap, so they can only shorten it, and they record nothing.
