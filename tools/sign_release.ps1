# Run in PowerShell 7 on the Windows release maintainer's account, after building dist.
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$version=(Get-Content -Raw -LiteralPath (Join-Path $root 'app/appinfo.json') | ConvertFrom-Json).version
if($version -notmatch '^\d+\.\d+\.\d+$'){throw 'Invalid version'}
$archive=Join-Path $root "dist/Zeppelin-PRO-$version.tar.gz"
$key=[System.Security.Cryptography.CngKey]::Open('ZeppelinPRO-IURIIBAD1-release-v1')
$ec=[System.Security.Cryptography.ECDsaCng]::new($key)
try {
    $pub=[IO.File]::ReadAllText((Join-Path $root 'runtime/release.pem')).Trim()
    if($pub -cne $ec.ExportSubjectPublicKeyInfoPem().Trim()){throw 'Unexpected signing key'}
    $signature=$ec.SignData([IO.File]::ReadAllBytes($archive),[Security.Cryptography.HashAlgorithmName]::SHA256,[Security.Cryptography.DSASignatureFormat]::Rfc3279DerSequence)
    $out=Join-Path $root "docs/release-v$version.sig"
    [IO.File]::WriteAllText($out,[Convert]::ToBase64String($signature)+"`n")
    Write-Output "Signed Zeppelin PRO $version"
} finally { $ec.Dispose(); $key.Dispose() }
