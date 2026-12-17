# Signing Zeppelin PRO releases

On-TV installation only accepts a newer stable release from this repository. It checks the archive digest and its ECDSA P-256 signature with the public key in `runtime/release.pem`. The user chooses when to install. The original installation and public key must come from a trusted source.

The maintainer signs the exact tested tarball on the Windows account that holds the non-exportable key. Losing that key requires a manually distributed trust update. Never put private signing material in a checkout, package, or CI variable.

1. Update all version fields, the backup path, accepted prior versions in `install/setup.py`, tests, workflow tag and bilingual documentation. Keep the authenticated on-TV upgrade entry point compatible.
2. Rebuild the manifest for all installer, app, runtime and service files. Pin its SHA-256 in the tag workflow. Run all tests, including the remote UI test.
3. Build with `python3 -B tools/build_release.py`. In PowerShell 7 run `./tools/sign_release.ps1`. Commit the Base64 signature in `docs/release-vVERSION.sig` with the tested sources. Tag the release. GitHub Actions verifies the rebuilt archive before publishing the archive, checksum and signature.
4. Verify a downloaded archive manually with the trusted public key if needed.

```sh
f=Zeppelin-PRO-2.3.3.tar.gz
sha256sum -c "$f.sha256"
openssl base64 -d -A -in "$f.sig" -out signature.der
openssl dgst -sha256 -verify runtime/release.pem -signature signature.der "$f"
```
