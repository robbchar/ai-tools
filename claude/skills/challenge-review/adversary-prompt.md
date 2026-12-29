Audit the review in this brief. Read the code at <head commit> in <cold tree> before ruling on any entry; a plausible argument is not evidence.

Read nothing outside <cold tree>, <scratch dir> and this brief: no other worktree or checkout, no `.ignored/` folder, and no plan, ticket, PR body or PR comment. Those hold earlier conclusions about this code, so rule on the code alone. When an entry is about one of those texts, the brief quotes the passage.

F (kept): CONFIRMED, PARTLY RIGHT or REFUTED. Then the severity: STANDS, RAISE to <level> or LOWER to <level>, on the scale given. Then the proposed fix: does it close the hole without opening another? Name a better fix if there is one. Try fixes only in <scratch dir>.

D (dismissed): STAYS DISMISSED, or REVIVED at <level>.

NEW: anything every earlier reviewer missed, in the F format. Start from the "Not probed" lists at the end of the brief before searching cold.

An entry tagged unverified is yours to settle: run a repro in <scratch dir> and report what printed. That lifts or confirms its cap. The exception is "breaks at <size>": a synthetic run confirms only the breaking point. Raise it only if the code, or a recorded measurement of deployed data, shows that real data gets that big. Refute it only if the breaking point is wrong or a cap keeps data below it. Otherwise it stays P3 *unverified*. An entry backed by a break no test caught is evidence, not opinion: to lower it, name the test that catches the break.

A supplied repro (`F<n>-…` or `D<n>-…` in <scratch dir>) is a claim too. Read it before you run it, check that it tests what the finding says, and write your own if it doesn't.

Cite file:line for every verdict, or the command you ran and what it printed. Do not modify <cold tree>.
