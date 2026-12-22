param([switch]$RuntimeOnly, [switch]$Update)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$root = Join-Path $PSScriptRoot 'voicebox_local'
$runtime = Join-Path $root 'runtime'
$exe = @(Get-ChildItem -LiteralPath $runtime -Recurse -Filter voicebox-server.exe -ErrorAction SilentlyContinue)
if ($exe.Count -ne 1 -or $Update) {
    New-Item -ItemType Directory -Force -Path $root | Out-Null
    $tag = 'v0.7.3'
    $release = Invoke-RestMethod -Uri ('https://api.github.com/repos/jamiepine/voicebox/releases/tags/' + $tag) -Headers @{'User-Agent'='ReviewStudio-Voicebox'}
    $asset = @($release.assets | Where-Object { $_.name -match '(?i)x64.*\.msi$' -and $_.browser_download_url -like ('https://github.com/jamiepine/voicebox/releases/download/' + $tag + '/*') })
    if ($asset.Count -ne 1) { throw 'Official Windows x64 MSI not uniquely found.' }
    $stage = Join-Path $root ('stage-' + [guid]::NewGuid().ToString('N'))
    $backup = Join-Path $root ('runtime-backup-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $stage | Out-Null
    try {
        $msi = Join-Path $stage $asset[0].name
        $unpack = Join-Path $stage 'runtime'
        Write-Host ('Downloading official compatible Voicebox ' + $tag)
        Invoke-WebRequest -Uri $asset[0].browser_download_url -OutFile $msi -UseBasicParsing
        if ($asset[0].digest -match '^sha256:([0-9a-fA-F]{64})$') { $expected = $Matches[1] } else { throw 'No SHA256 in release metadata; automatic install refused.' }
        if ((Get-FileHash -LiteralPath $msi -Algorithm SHA256).Hash -ne $expected) { throw 'SHA256 mismatch.' }
        New-Item -ItemType Directory -Path $unpack | Out-Null
        $args = '/a "' + $msi + '" TARGETDIR="' + $unpack + '" /qn /norestart /l*v "' + (Join-Path $root 'install.log') + '"'
        $p = Start-Process -FilePath msiexec.exe -ArgumentList $args -Wait -PassThru
        if ($p.ExitCode -notin @(0,3010)) { throw ('MSI extraction failed: ' + $p.ExitCode) }
        $newExe = @(Get-ChildItem -LiteralPath $unpack -Recurse -Filter voicebox-server.exe)
        if ($newExe.Count -ne 1) { throw 'Voicebox server not found uniquely in extracted MSI.' }
        if (Test-Path $runtime) { Move-Item -LiteralPath $runtime -Destination $backup }
        try { Move-Item -LiteralPath $unpack -Destination $runtime }
        catch { if (Test-Path $backup) { Move-Item -LiteralPath $backup -Destination $runtime }; throw }
        # Keep backup; models/data/HF caches never moved or removed.
        Write-Host ('Installed compatible runtime ' + $tag + '; existing data preserved.')
    } finally { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
}
if ($RuntimeOnly) { Write-Host 'Runtime ready; download a model/profile separately using setup_voicebox_offline.bat.'; exit 0 }
& "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\voicebox_local.py"
if ($LASTEXITCODE -ne 0) { throw 'Voicebox model preparation failed. See backend.log.' }
