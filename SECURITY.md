# Privacy and security

Runtime data belongs in `.local-data/`, never in GitHub issues or attachments.
Use fictional reproductions when reporting problems. Do not publish credentials,
Chrome profiles, browser traces, source documents or form reports.

If you find an issue that could expose user data or cause unintended submission,
report it using the repository's private vulnerability reporting feature when
available. Otherwise open an issue containing only a general description and ask
for a private reporting channel; do not include the exploit or personal data.

The project uses source evidence and conservative browser actions, but cannot
control a site's own input handlers or autosave behavior. Real forms require
manual review. Debugging ports must stay on loopback and the dedicated Chrome
profile should be closed after use. There is no automatic update or telemetry service.

The review UI binds only to `127.0.0.1` and requires a random session token for
private API access. Keep its printed URL private. It rejects unexpected Host/Origin
headers, does not expose the data directory as static files, and requires an explicit
confirmation after a fresh preview before applying changes. Reports can include
existing and source values; keep both JSON and HTML reports out of public uploads.
