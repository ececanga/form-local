# Desktop beta

The desktop app bundles Python, Playwright's driver and the application. Google
Chrome must already be installed. No terminal or debug-port entry is needed for
the normal workflow. Browser binaries are not bundled; no browser is downloaded at
runtime. The UI opens in Chrome and runs on a randomly allocated loopback port.

## Start and finish

On macOS, drag FormLocal.app from the DMG to Applications and open it. On Windows,
run the per-user installer and use the Start menu shortcut. Use **Quit** inside the
review workspace to stop the local server. Your form's Chrome window stays open.
Close Chrome yourself when finished. Reopening the desktop app opens the running
instance instead of starting another writer against the same data.

On macOS, the Dock icon and Finder reopen the Chrome review window even if you
closed it. The FormLocal menu also offers **Open FormLocal** and **Quit FormLocal**.
The native event loop stays responsive while browser actions run in the background.

Current test installers are explicitly **unsigned-testing**. They are for build
verification, not a signed public launch. Do not disable Gatekeeper, SmartScreen or
other OS protections. Until certificates are configured, developers can run the
source version. Signing and notarization have not been exercised without credentials.

## First workflow

Use **Try a practice form** for a fictional event walkthrough. It opens its own
`example` project and preserves your current project. The same button resumes it
after restarting. For your own form, choose a separate project from the sidebar
(or **Projects** on mobile) and follow the four numbered steps:

1. **Open your form:** paste the exact address and open Chrome. Sign in manually,
   open the form page and choose **Find form fields**. The address's hostname and
   browser connection are managed automatically; additional hosts use Advanced settings.
2. **Add documents:** choose your files and select **Read my documents**. Scans and
   complex prose may need preparation; JSON supports structured fields.
3. **Review details:** check source quotations and confirm values. Explain any
   corrections or source disagreements. Choose a target field and save it, or use
   **Choose on page**, click the field in Chrome and explicitly save the choice.
   Escape cancels selection; it expires after 45 seconds. Ambiguous or unnamed
   fields require an accessible site fix or a reviewed advanced field configuration.
4. **Preview & fill:** check the preview, approve it explicitly, then fill. Return
   to Chrome for the final review, attachments and submission. Repeated-record
   editors still require advanced configuration; visual selection covers individual fields.

Setup checks, encrypted backup/restore, deletion and optional measurements are in
**Settings & help**. Working documents remain ordinary local files. See the
[review guide](review-ui.md) for details and current limitations.

Selection intercepts normal pointer, keyboard and submit events temporarily. It
does not fill or activate the selected control. It cannot govern arbitrary scripts
that a website has already installed; use authorized drafts and review the result.

## Local data and recovery

Desktop data lives outside the installation directory:

| OS | Default directory |
| --- | --- |
| macOS | `~/Library/Application Support/FormLocal/` |
| Windows | `%LOCALAPPDATA%\FormLocal\` |
| Linux source launcher | `${XDG_DATA_HOME:-~/.local/share}/FormLocal/` |

CLI commands retain their `.local-data/` default. `FORMLOCAL_DATA_DIR` overrides
either default; choose a private directory outside synced folders and Git.

Working files are **plaintext**. OS full-disk encryption and account permissions
protect them according to your machine's configuration. There is no integrated
keychain-backed vault or app-password lock yet.

Encrypted backups use the established `cryptography` Fernet API and its documented
password-based key derivation recipe. Choose a passphrase of at least 12 characters
and keep it separately. The backup includes profile evidence, documents, mappings,
reports and optional pilot results; it excludes Chrome cookies, sessions and logs.
The beta supports 8 MB / 1,000 included files. Browser downloads may go to a synced
Downloads folder; choose your backup destination deliberately.

Restore into a new, completely empty workspace. Source paths are rebased and their
hashes retained. A wrong passphrase or invalid archive leaves the workspace empty.
Log in again, inspect the page and make a fresh preview before applying.

Delete removes the selected workspace's profile, documents, mappings and reports.
It is ordinary file deletion, not secure erasure. Chrome authentication remains in
`workspaces/<name>/browser/`; the review-only Chrome profile is `review-browser/`.
Quit FormLocal, close those Chrome windows, then remove those directories if you
also want their browser data removed. Uninstalling the app preserves local data.

## Build and signing

Use the target OS and architecture; PyInstaller does not cross-compile installers.

```sh
python -m pip install -r requirements-desktop.lock
python -m pip install --no-deps -e .
python scripts/build_desktop.py --installer
python scripts/smoke_desktop.py dist/FormLocal.app/Contents/MacOS/FormLocal
# Windows executable: dist/FormLocal/FormLocal.exe
```

The Desktop beta workflow builds Apple Silicon, Intel macOS and Windows x64 test
installers, starts their frozen worker and local UI, and exercises Windows install
and uninstall. It uploads unsigned artifacts; it does not imply certificate validation.

For macOS signing, install a Developer ID Application identity in your login
keychain. Set `FORMLOCAL_SIGN_IDENTITY` to its identity name. Configure a notarytool
keychain profile using Apple's documented process and set `FORMLOCAL_NOTARY_PROFILE`
to that profile name. Run the same build command; it signs collected binaries,
submits the DMG for notarization, waits, staples and validates the ticket. A DMG
named `signed` alone is not evidence of notarization: retain the successful notary
and stapler results before distribution.

For Windows, obtain a code-signing certificate and a supported signing provider.
Use the Windows SDK's SignTool to sign the application before compiling the installer,
then sign and verify the resulting installer. Certificate-provider/HSM setup is
external; no private key or certificate password belongs in this repository.
The automated workflow currently produces unsigned test installers only.

References: [PyInstaller usage](https://pyinstaller.org/en/stable/usage.html),
[Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution),
[Inno Setup compiler](https://jrsoftware.org/inno-setup/documentation/topic_compilercmdline.htm),
[Microsoft SignTool](https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool),
[cryptography password recipe](https://cryptography.io/en/46.0.0/fernet/#using-passwords-with-fernet).
