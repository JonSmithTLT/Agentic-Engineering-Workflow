**J09's scripted pass and its capture tool.** `eval/experiments/f8-elicitation/capture.py` takes each J09 read at
its boundary and writes the capture the scorer reads; `score.py` now owns the capture's keys and refuses a complete
capture that lacks one. `tests/integration/test_f8_j09_journey.py` is the model-free journey regression the J09
README asks for: a scripted Lead, the operator's own answer and the broker's real wake queue, read through the
capture tool and passed by the scorer.

**What remains.** The live UAT run of J09: its private fixture and oracle, and an evaluator read of the delivered
wakes on a live Lead (the Lead's server password stays in the broker, and the wake queue keeps only the last
delivered wake's id), as well as the approval cutover and per-requirement close-out above.
