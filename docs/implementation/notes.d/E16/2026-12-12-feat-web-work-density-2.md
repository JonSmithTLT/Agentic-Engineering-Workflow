Checkpoint 2 of the Work density plan (#735) keeps State and View visible and groups Kind and Direct parent under
Filters. The summary shows active filters. Clearing them resets pagination and preserves the selected record, view
and phone pane.

**What remains** for E16 includes checkpoint 3's assessment of Work detail organisation and the strict premium
audit of checkpoint 2 (#735 review m3). The installed tooling lacked `audit_project.py`. Run it with
`--mode strict --no-write` against the frozen frontend at `2d55e15cd3f79e73da671dfda8a11cf7d6119f18` when
available and record the result.

Checkpoint 3 must also address these findings from #735 and verify them with Filters closed on desktop and phone.

- m1. For an invalid Direct parent in a deep link, open Filters to expose the field or explain how to open Filters
  and correct or clear it. Keep the invalid request blocked.
- m2. Keep the scope limit visible by default. Unfiltered results include at most 20 recent archived records.
  Choose DONE or CANCELLED in State for older finished work.
- n1. Include State's default, “Active + recent finished”, in the no-filter summary alongside Kind and Direct parent.

The broader dashboard density review and the backend design for per-work invocation history remain open.
