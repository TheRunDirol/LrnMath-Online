# Desktop release workflow

The repository contains the packaging recipe, not a published installer. Build on a clean Windows x64 runner after installing `requirements-build.txt` and Inno Setup 6.

```powershell
python -m pip install -r requirements-build.txt
.\scripts\build_desktop_release.ps1 -Version 1.2.3
```

The script creates `dist/release/LrnMath.exe`, `LrnMath-Portable.zip`, an Inno Setup installer when `ISCC.exe` is available, SHA-256 sidecars, and a local manifest. Release artifacts stay in ignored build output and must be reviewed before attaching them to a GitHub Release. Do not commit the generated binaries.

The installer is per-user and does not remove the Qt AppData directory during upgrades or uninstall. The app stores SQLite data under the user's application data location; confirm that location and an upgrade backup on a real Windows machine before distributing.

The build embeds only the allowlisted public application configuration produced by `scripts/desktop_env.py`. AI provider API keys, database credentials, service-role keys, and signing secrets are excluded and must never be supplied to the packaging process as build-time values.

For the Website, set the non-secret Vercel environment variable `LRNMATH_GITHUB_RELEASE_REPOSITORY` to the public `owner/repository` containing releases. Upload assets named exactly `LrnMath-Setup.exe` and/or `LrnMath-Portable.zip`. The public metadata endpoint only exposes GitHub HTTPS asset URLs with a valid SHA-256 digest; with no matching release or digest, the UI stays in its unpublished state. Vercel deploys the code but does not build or host the large binaries.

The Download UI and release metadata endpoint have automated unit coverage. Browser presentation and a real GitHub Release URL remain manual checks.
