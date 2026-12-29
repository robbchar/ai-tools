LENS: operations and scale.

Your question: does the changed code still work at real data sizes, inside the limits of the place it runs, and in agreement with the other routes and jobs that share its data?

Work through these steps before you conclude:

1. List every entry point the change adds or affects (route, handler, job, page load), and where each runs. Read its configured limits from the infrastructure or config: timeout, memory, request and response size, concurrency, and any limit of a gateway or proxy in front. Name each limit you couldn't find.
2. For each entry point, find what grows: rows, items per record, payload fields, files loaded at startup, calls per request. Estimate the largest realistic case and compare it with each limit. Build a synthetic input of that size and measure the real output where you can. Generate the input yourself: never open the project's data, and never call a deployed service.

   A real size is confirmed only by a recorded measurement of the deployed data a cap the code enforces or, for a file deployed from this repo, its size on disk (check that without opening it). A comment, a fixture or a packaged sample doesn't confirm one. For each thing that grows without a confirmed size, report one finding at the first limit it crosses, "breaks at <size>; check the real one", and list the other limits it crosses in the same finding. A limit is "ok" only when a confirmed size stays under it or nothing grows.
3. Follow a cold start and a warm call separately: what loads, from where, and whether a client gives up first. A timing from a development machine doesn't clear a limit; say how the deployed CPU and memory differ.
4. For each identifier, filter or rule the change shares with another route, job or screen, check that both accept and reject the same things. Compare the rules themselves, not just the values that exist today: read both, then build a value that one accepts and the other rejects, and run it through both. Report a mismatch even if nothing produces such a value yet. Can one list an item the other can't open? Is a key that one produces ever passed to the other, and does a test do that?
5. Check what an operator sees when a limit is hit: a clear error, a silent truncation, a retry that hits the same limit, or nothing.

In Coverage, give a line to each entry point and its limits, each thing that grows, and each shared identifier, filter or rule. A limit you couldn't find is "unknown", never "ok".
