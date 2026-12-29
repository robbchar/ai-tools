---
name: security-web
description: >-
  Security traps specific to Robb's web stack: React/Vite, Firebase (Auth,
  Firestore rules, Cloud Functions, Hosting) and MySQL (mysql2, Drizzle). Use
  when writing or reviewing auth, security rules, Cloud Functions, database
  queries or client config in that stack.
---

# Web security: stack-specific traps

This covers only what is easy to get wrong in this stack. For a general pass over
a branch, run `/security-review` as well.

## React and Vite

- Every `VITE_*` variable, everything in Vite's `define`, and anything a deploy
  script puts in `window.__CONFIG__` is public. A real secret there is
  compromised: rotate it, don't just remove it.
- Firebase web config (`apiKey`, `projectId`, ...), Stripe publishable keys and
  Sentry DSNs are meant to be public. Not a finding.
- Config injected at deploy time: write a separate `/config.js`, because an inline
  script breaks `script-src 'self'`. JSON-encode the values; never `sed` them in.
- Production source maps: off, or `hidden` and uploaded only to error tracking.
- Markdown rendered through `marked` or `markdown-it` needs a sanitizer. Check the
  scheme of any user-supplied `href`.

## Cloud Functions

- Every function is a public endpoint, whatever the UI does. `onRequest` must call
  `verifyIdToken` before touching data. `onCall` receives the caller's auth but
  doesn't require it: check for null (`request.auth` in v2, `context.auth` in v1).
- Never trust a `uid` from the request body.
- Validate the body with a schema. Allow CORS origins by exact match. Add rate
  limiting to auth and expensive functions; `onRequest` has none.
- Use Application Default Credentials. Never commit or ship a service account key.

## Firestore rules

The rules are the authorization layer whenever the client talks to Firestore.

- `if request.auth != null` alone lets any signed-in user touch every document in
  the collection. Scope to the owner.
- Check `resource.data` for updates and deletes, and `request.resource.data` for
  creates. An update needs both, or the owner field can be reassigned.
- Restrict fields with `keys().hasOnly([...])`, so a client can't set `role` or
  `isAdmin`.
- Rules combine with OR: a broad wildcard match overrides a strict one below it.
- `if true` needs a comment saying the data is meant to be public.
- Test allowed and denied cases for each path in the emulator.

## Firebase Hosting

- Security headers go in `firebase.json` under `hosting.headers`: CSP with
  `frame-ancestors 'none'`, `nosniff`, HSTS and `Referrer-Policy`.
- The Firebase SDK needs its Google API hosts in `connect-src`, and Auth sign-in
  flows usually need `frame-src` too. Check the browser console for violations.

## MySQL

- Pass values as `?` parameters. Prefer mysql2's `execute()`, which uses prepared
  statements; `query()` escapes parameters on the client.
- In Drizzle, `${value}` inside a `sql` template is a bound parameter.
  `sql.raw()` is not: never give it input.
- Table names, column names and sort direction can't be parameters. Allowlist them.
- Put ownership in the query (`WHERE id = ? AND user_id = ?`) and return 404, not
  403, when nothing matches.
- Require TLS for any database that isn't local, and don't connect as an admin user.

## Reporting a finding

Give the severity, `path:line`, a concrete exploit (who sends what, and what they
get) and the smallest fix. Rate by real exploitability in this codebase. If you
can't describe the exploit, call it an observation.
