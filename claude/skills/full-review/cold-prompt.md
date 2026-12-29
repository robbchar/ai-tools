Review the change <range> in <repo>. You did not write it. Find what is wrong with it: bugs it introduces, behavior that breaks for a user or operator under some state or sequence of events, and changed behavior that no test would catch if it broke.

For each finding give: a severity (P1 wrong data, security hole or outage; P2 wrong behavior a user or operator will hit; P3 low impact), `path:line`, the exact input, state or sequence of events that triggers it, the wrong result, and your evidence. Prove findings by running code where you can: write a throwaway test, or break the code and see whether tests notice. Save each repro in <scratch> under the finding's number, and name that file in the finding. Restore any tracked file you change. No style notes. Finding nothing is a valid result. Reply in markdown with every finding, most severe first.

Read and write only inside <repo> and <scratch>. Never read: <off-limits paths>.

<run notes>
