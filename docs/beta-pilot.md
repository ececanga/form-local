# FormLocal pilot

This is a test protocol, not evidence of completed user research. No external
testers have been recruited or contacted by this project.

## Audience and promise

Start with researchers repeatedly completing programme applications, conference
registrations and professional profiles. The promise to test is: reuse verified
local information, review what will change, and keep control of the final form.
Support accessible forms through reviewed mappings; do not promise universal filling.

## Five people, three forms each

The maintainer chooses five willing adults and obtains their agreement to test.
Each person chooses three forms they are authorized to use, ideally one from each
category above. Use a saved draft or a sandbox; final submission remains manual.
Do not ask testers to send CVs, documents, browser profiles or production reports.
No invitations are sent by the app.

1. Record OS, Chrome version and whether installation succeeds without developer help.
2. Try the fictional example first. Check the preserved surname conflict and that
   no submission occurred. A restart should require a fresh preview.
3. Time a manual completion and an assisted completion on comparable drafts.
   Counterbalance which goes first where possible. Do not submit duplicate applications.
4. Record first setup separately from reuse. Include document import, confirmation,
   mapping, conflict handling and final checking in assisted time.
5. Check every written field against the source, including dates, select options,
   language levels and repeated entries. Record fields checked and fields correct.
6. Use the optional local measurement panel. Compare negative time savings honestly.
7. Ask: Where did you get stuck? Which action felt unclear? Would you use this again?
   What would you expect to pay for a maintained version, if anything?
8. Let testers inspect and voluntarily share the redacted diagnostic export.
   It contains OS, app version, status counts and entered measurements only.

Track completed forms per person outside the app using pseudonyms. Do not publish
individual results without permission. Fifteen forms is a small discovery sample,
not a statistically reliable estimate of accuracy or demand.

## Decision gates

- Installation: all five participants start the signed build without terminal help.
- Safety: zero unintended submissions or unreviewed conflicting-value replacements.
- Usability: at least four participants finish a supported form without maintainer editing JSON.
- Reliability: all writes are checked; document every incorrect write and fix it before a wider release.
- Value: compare median first-setup and reuse times separately. Do not claim savings
  unless the measurements support them.

If the mapping step dominates, prototype a Chrome side panel and local companion
next. If users do not return, narrow the workflow before adding subscription billing.
Test optional paid maintained adapters or team features only after repeat usage exists.

## Release checklist

- Source CI and native installer smoke tests are green at the release commit.
- Fresh installation, restart, backup recovery and deletion are exercised.
- Distribution is signed and macOS is notarized before inviting ordinary testers.
- Public artifacts contain only source code and fictional fixtures.
- The limitations and local-data location are visible in the onboarding guide.
- Real-user testing, pricing and willingness to pay remain unvalidated until measured.
