# ClipMind

ClipMind watches Obsidian text notes for Xiaohongshu and Douyin links, downloads the media, and adds WhisperX transcripts back into the note as Obsidian embeds.

## Layout

```text
src/clipmind/              App code, media sync, transcription, GUI
vendor/xhs-downloader/     Vendored Xiaohongshu downloader source
vendor/douk-downloader/    Vendored Douyin downloader source
config/                    Copied downloader settings
scripts/                   Local setup helpers
src-tauri/                 Tauri desktop shell
frontend/                  TypeScript UI
```

The vendored downloader source intentionally excludes virtual environments, caches, downloaded media, and database files.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
scripts/setup_downloaders.sh
pnpm install
```

Then launch the Tauri development app:

```bash
pnpm tauri dev
```

The Tauri shell runs the Vite/TypeScript UI and starts the Python workflow
through the local `.venv/bin/python` interpreter. Python task output is emitted
as JSON Lines and streamed back into the desktop UI as logs and progress events.

Use `ClipMind > Settings...` or `Cmd+,` to open the Settings window and paste
your own Xiaohongshu and Douyin browser cookies. The app stores them in the
downloader settings files that the vendored tools already read, so users do not
need to hand-edit JSON configuration files.

## Developer Commands

```bash
# Run the structured Python workflow CLI directly
PYTHONPATH=src .venv/bin/python -m clipmind.cli run download --path /path/to/notes
PYTHONPATH=src .venv/bin/python -m clipmind.cli run transcribe --path /path/to/notes
PYTHONPATH=src .venv/bin/python -m clipmind.cli run all --path /path/to/notes --force

# Check the frontend and Rust shell
pnpm run build
cd src-tauri && cargo check

# Generate app icons (requires ImageMagick)
./scripts/generate-icons.sh
```

## Building for Release

### Prerequisites

1. **Apple Developer Account** - Required for code signing and notarization
2. **Developer ID Certificate** - Request from Apple Developer portal
3. **Tauri Signing Key** - Generate Ed25519 key pair for update signing

### Generate Signing Keys

```bash
# Generate Tauri Ed25519 signing key (for updates)
openssl rand -base64 32 > tauri_private_key.pem
# Keep tauri_private_key.pem secure, add to GitHub secrets as TAURI_SIGNING_PRIVATE_KEY

# Generate Sparkle Ed25519 signing key (for appcast updates)
openssl rand -base64 32 > sparkle_private_key.pem
# Keep sparkle_private_key.pem secure, add to GitHub secrets as SPARKLE_PRIVATE_KEY
```

### GitHub Repository Variables

Set these in your repository's Settings > Variables:

| Variable | Description |
|----------|-------------|
| `MACOS_SIGNING_IDENTITY` | Your Developer ID Application certificate name |
| `APPLE_TEAM_ID` | Your Apple Developer Team ID |
| `CODESIGN_IDENTITY` | Same as MACOS_SIGNING_IDENTITY |

### GitHub Repository Secrets

Set these in your repository's Settings > Secrets:

| Secret | Description |
|--------|-------------|
| `APPLE_DEVELOPER_CERTIFICATE_P12` | Base64-encoded .p12 certificate |
| `APPLE_DEVELOPER_CERTIFICATE_PASSWORD` | Certificate password |
| `APPLE_ID` | Apple ID email for notarization |
| `APPLE_APP_SPECIFIC_PASSWORD` | App-specific password for notarization |
| `TAURI_SIGNING_PRIVATE_KEY` | Private key content for Tauri updates |
| `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` | Private key password |
| `SPARKLE_PRIVATE_KEY` | Private key for Sparkle appcast signing |

### Creating Certificates

```bash
# Create Developer ID Application certificate
# 1. Go to Apple Developer Portal > Certificates
# 2. Create "Developer ID Application" certificate
# 3. Download and convert to .p12:
openssl x509 -inform DER -in developer_id.cer -out developer_id.pem
openssl pkcs12 -export -inkey.key -in developer_id.pem -out certificates.p12
# Base64 encode for GitHub:
base64 -i certificates.p12 | pbcopy
```

### Release Process

1. **Update version** in:
   - `pyproject.toml`
   - `package.json`
   - `src-tauri/Cargo.toml`
   - `src-tauri/tauri.conf.json`

2. **Create and push tag:**
   ```bash
   git tag v0.1.0
   git push origin v0.1.0
   ```

3. **GitHub Actions workflow** will:
   - Build the macOS app
   - Sign with Developer ID certificate
   - Notarize with Apple
   - Create DMG installer
   - Upload to GitHub Releases

4. **Manual steps after release:**
   - Edit the GitHub Release draft
   - Add release notes
   - Publish the release

### First Release Checklist

- [ ] Apple Developer account configured
- [ ] Developer ID certificate installed locally
- [ ] Certificates converted to .p12 and base64-encoded
- [ ] All secrets configured in GitHub
- [ ] All variables configured in GitHub
- [ ] Test signing locally before first CI release
- [ ] Create app icon (1024x1024 PNG, run `./scripts/generate-icons.sh`)
- [ ] Test notarization on clean macOS VM

## App Icon

The app requires icons in `src-tauri/icons/`:

| File | Size |
|------|------|
| `32x32.png` | 32x32 |
| `128x128.png` | 128x128 |
| `128x128@2x.png` | 256x256 |
| `icon.icns` | macOS icon set |
| `icon.ico` | Windows icon |

Generate icons from a 1024x1024 source:

```bash
# 1. Create icon-source.png (1024x1024)
# 2. Install ImageMagick: brew install imagemagick
# 3. Run:
./scripts/generate-icons.sh
```

## User Data Locations

| Purpose | Path |
|---------|------|
| App config | `~/Library/Application Support/ClipMind/` |
| Caches | `~/Library/Caches/ClipMind/` |
| Logs | `~/Library/Logs/ClipMind/` |

## License Notes

The vendored downloader projects use GPL-3.0 licensing. When distributing:
- Preserve upstream license files in `vendor/`
- Include third-party notices
- Note that downloaded content is for personal use only

## Troubleshooting

### "Python environment not found"
```bash
python3 -m venv .venv
.venv/bin/pip install -e .
```

### "ffmpeg not found"
Install ffmpeg via Homebrew:
```bash
brew install ffmpeg
```

### "WhisperX model not found"
The app downloads WhisperX models automatically on first use. If issues persist:
```bash
.venv/bin/python -c "import whisperx; whisperx.download_models()"
```

### Notarization fails
Ensure you have an Apple Developer account with proper permissions and your certificates are valid.
