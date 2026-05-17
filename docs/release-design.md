# ClipMind macOS App Release Design

## Goal

Ship ClipMind as a macOS-only desktop app that can be distributed through GitHub Releases, checked for updates in-app, and later upgraded through Sparkle.

Current scope:

- macOS-only.
- GitHub Releases as the public release channel.
- Sparkle as the formal update framework.
- Apple Developer ID signing and notarization as part of the production release design.
- Keep the first implementation phased: packaging first, then signing/notarization, then Sparkle updates.

## Current State

ClipMind is currently a Python app using:

- `pywebview` for the desktop GUI.
- Local HTML UI in `src/clipmind/gui.html`.
- Python workflow code in `src/clipmind`.
- Vendored Xiaohongshu and Douyin downloaders in `vendor/`.
- WhisperX and ffmpeg for transcription.

This is not yet a formal macOS app. Missing pieces include:

- `.app` bundle build.
- App icon and bundle metadata.
- Stable bundle identifier.
- Code signing.
- Notarization.
- Release artifact creation.
- Update feed.
- Sparkle integration.
- GitHub Actions release pipeline.
- User-facing update UI and error states.

## Recommended Open Source Stack

Use existing tools instead of building update and packaging infrastructure from scratch:

- Packaging: start with PyInstaller or py2app.
- Updates: Sparkle 2.
- Distribution: GitHub Releases.
- Release automation: GitHub Actions.
- Signing and notarization: Apple `codesign` and `notarytool`.

Recommended order:

1. Package a working `.app`.
2. Add signing and notarization.
3. Add GitHub release automation.
4. Add Sparkle appcast and update checks.

Do not start with Sparkle before the `.app` bundle is stable. Sparkle updates a macOS app; it does not solve the packaging problem by itself.

## App Identity

Decisions needed:

- App name: `ClipMind`.
- Bundle identifier: recommended `com.emily.clipmind` or another reverse-DNS ID you control.
- Minimum macOS version: decide before packaging. Recommended first target: macOS 13+ unless older support is required.
- Architecture: choose either Apple Silicon only first, or universal2.

Recommendation:

- Use `ClipMind.app`.
- Use a stable bundle ID from the beginning.
- Start with Apple Silicon if this is for your own users; move to universal2 if external users need Intel support.

## Packaging Design

The packaged app must include:

- Python runtime or frozen executable.
- `src/clipmind` app code.
- `gui.html`.
- Vendored downloader source or packaged downloader commands.
- Any required config templates.
- ffmpeg strategy.
- WhisperX strategy.

Important packaging risk:

- WhisperX, torch, and pyannote-related dependencies can make the app very large and harder to freeze.
- The downloader projects each have their own Python dependencies.
- Bundling three Python environments inside one app may be simpler operationally but large.
- Sharing one environment may be cleaner but requires dependency conflict testing.

Recommended first packaging strategy:

- Build the main app with PyInstaller or py2app.
- Keep vendor downloader environments as app-managed resources initially.
- Do not attempt full auto-install of WhisperX models during packaging; make first-run setup explicit.

Open decision:

- Whether to bundle ffmpeg inside the app or require Homebrew/system ffmpeg.

Recommendation:

- For private beta, require ffmpeg installation and detect it at startup.
- For public release, bundle ffmpeg or provide a guided installer/check.

## Sparkle Update Design

Sparkle needs:

- Sparkle framework embedded in the app.
- `SUFeedURL` in `Info.plist`.
- `SUPublicEDKey` in `Info.plist`.
- A private EdDSA signing key stored securely outside the repo.
- An appcast XML feed hosted somewhere stable.
- Release archives signed with Sparkle's `sign_update`.

GitHub Releases can host:

- `ClipMind-0.1.0.zip` or `.dmg`.
- `appcast.xml`.
- Release notes.

Typical update flow:

1. App starts.
2. Sparkle checks appcast URL.
3. Sparkle compares current app version to latest appcast item.
4. User sees update prompt.
5. User approves update.
6. Sparkle downloads, verifies, installs, and relaunches.

First implementation can be simpler:

- Query GitHub Releases API directly.
- Show a custom "New version available" prompt.
- Open the GitHub Release page.

Then replace or augment this with Sparkle once packaging/signing is stable.

## Signing and Notarization

Production macOS distribution needs:

- Apple Developer account.
- Developer ID Application certificate.
- App-specific password or App Store Connect API key for notarization.
- Hardened runtime enabled.
- Entitlements file if needed.
- `codesign` command in release script.
- `notarytool submit`.
- `stapler staple` after notarization succeeds.

Release build order:

1. Build `.app`.
2. Embed Sparkle framework.
3. Set `Info.plist` metadata.
4. Sign nested binaries/frameworks.
5. Sign the app with hardened runtime.
6. Notarize the archive or dmg.
7. Staple notarization ticket.
8. Create release archive.
9. Sign release archive for Sparkle.
10. Update appcast.
11. Upload GitHub Release assets.

## GitHub Repository Settings

Needed:

- GitHub repo for ClipMind.
- Protected release branch or tag convention.
- Release tags like `v0.1.0`.
- GitHub Actions workflow for build/release.
- GitHub Actions secrets:
  - `APPLE_DEVELOPER_ID_CERTIFICATE_BASE64`
  - `APPLE_DEVELOPER_ID_CERTIFICATE_PASSWORD`
  - `APPLE_TEAM_ID`
  - `APPLE_NOTARY_ISSUER_ID` or Apple ID credentials
  - `APPLE_NOTARY_KEY_ID`
  - `APPLE_NOTARY_KEY`
  - `SPARKLE_PRIVATE_KEY`

Do not commit:

- Apple certificates.
- Sparkle private key.
- Notarization credentials.
- User cookies.
- Downloader databases.
- Downloaded videos.
- WhisperX model cache.

## User Data and Config

The app should not write runtime data inside the app bundle.

Use:

- `~/Library/Application Support/ClipMind/` for app config and downloader settings.
- `~/Library/Caches/ClipMind/` for caches.
- `~/Library/Logs/ClipMind/` for logs.

Needed features:

- First-run setup screen.
- Vault folder selection.
- ffmpeg availability check.
- Downloader environment check.
- WhisperX availability check.
- Clear error messages with "Fix" actions.
- Logs button or "Reveal logs in Finder".

## Update Notifications

Minimum user-facing behavior:

- Check on startup, no more than once per day.
- Manual "Check for Updates" menu item or button.
- Show current version.
- Show latest version and release notes.
- Let user skip a version.

With Sparkle:

- Sparkle can own the update prompt and install flow.
- App should still expose a "Check for Updates..." command.

## Legal and Distribution Notes

The vendored downloader projects use GPL-3.0 licensing. A public release needs:

- Preserve upstream license files.
- Preserve upstream attribution.
- Understand whether distributing ClipMind with these vendored components affects the whole app license.
- Include third-party notices.

Also consider:

- Platform terms for downloading content from Xiaohongshu/Douyin.
- Privacy statement explaining local vault access and network requests.
- Clear statement that downloads/transcripts run locally unless a dependency calls external services.

## Phased Roadmap

### Phase 1: Package Locally

- Choose PyInstaller or py2app.
- Add icon.
- Add bundle ID and version metadata.
- Produce `ClipMind.app`.
- Launch app by double-clicking.
- Confirm media sync and transcription still work.

### Phase 2: Private GitHub Release

- Create release script.
- Produce `.zip` or `.dmg`.
- Upload manually to GitHub Releases.
- Add in-app GitHub Releases API check.
- Prompt user to open latest release page.

### Phase 3: Signing and Notarization

- Add Developer ID signing.
- Add hardened runtime.
- Add notarization and stapling.
- Document certificate and secret setup.
- Verify on a clean Mac user account.

### Phase 4: Sparkle

- Embed Sparkle.
- Generate Sparkle EdDSA keys.
- Add `SUFeedURL` and `SUPublicEDKey`.
- Generate `appcast.xml`.
- Sign update archives.
- Add "Check for Updates..." menu item.
- Validate update from `0.1.0` to `0.1.1`.

### Phase 5: Automated Releases

- Add GitHub Actions build workflow.
- Build on macOS runner.
- Sign and notarize in CI.
- Generate release archive.
- Generate and publish appcast.
- Create GitHub Release from tag.

## Checklist

Before implementation:

- [ ] Confirm bundle identifier.
- [ ] Confirm minimum macOS version.
- [ ] Confirm Apple Silicon only vs universal2.
- [ ] Choose PyInstaller or py2app.
- [ ] Decide ffmpeg bundle vs prerequisite.
- [ ] Decide WhisperX/model install strategy.
- [ ] Create app icon.
- [ ] Create GitHub repository/release naming convention.
- [ ] Create Apple Developer credentials.
- [ ] Generate Sparkle keys.

First technical milestone:

- [ ] `ClipMind.app` launches locally.
- [ ] GUI loads.
- [ ] Folder picker works.
- [ ] `.md` and `.txt` scan works.
- [ ] Vendor downloader paths resolve inside the app.
- [ ] Transcription path works or gives actionable setup error.

