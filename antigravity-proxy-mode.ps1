# antigravity-proxy-mode.ps1 - decide whether this Antigravity install needs the DLL hook
#
# WHY THIS EXISTS (evidence, 2026-12-13)
# --------------------------------------
# Antigravity v2.39.0 (2026-12-08) official changelog, verbatim:
#   "Fixed an issue where sign-in and backend requests on Windows and macOS
#    ignored OS system proxy settings and timed out unless proxy environment
#    variables were set."
# That is exactly the defect the version.dll (MinHook) hook worked around:
# the Go language_server ignored the Windows system proxy, so we hooked Winsock
# to force its sockets through mihomo 127.0.0.1:7897.
#
# On v2.39+ the system proxy (set by system-proxy.ps1 -> 127.0.0.1:7897) is
# honoured natively, so the DLL is no longer injected. Older installs still
# need it. Hence: version-adaptive, NOT a hard delete. The DLL directory is
# kept for rollback / offline / gradual-rollout cases.
#
# HOW THE VERSION IS READ
# -----------------------
# resources/app/version is the ELECTRON version (e.g. 44.9.1), NOT the product
# version. The reliable source is the FileVersion resource of Antigravity.exe
# (e.g. 2.38.0). We use that. Tooling like FileVersionInfo is already available
# in PowerShell 5.1; no external dependency.
#
# ASCII-only on purpose (PowerShell 5.1 + UTF-8 no-BOM = GBK decode trap).
#
# Usage (prints ONE line of two bare tokens, exit code 0 always):
#   powershell -NoProfile -ExecutionPolicy Bypass -File antigravity-proxy-mode.ps1
#   -> hook    2.38.0   (needs version.dll)
#   -> native  2.39.0   (system proxy is enough)
#   -> none    -        (Antigravity not found - no hook needed)
#   -> unknown -        (version unreadable - fail safe to hook)
# Bare tokens on purpose: trivial to parse from both .bat (for /f tokens=1,2)
# and PowerShell (-split). No '=' / quoting to trip the GBK/bat parser.

param([string]$ExePath)

$mode = 'unknown'
$ver  = ''

if ($ExePath -and (Test-Path $ExePath)) {
    $exe = $ExePath
} else {
    $exe = Join-Path $env:LOCALAPPDATA 'Programs\antigravity\Antigravity.exe'
    if (-not (Test-Path $exe)) {
        $exe = Join-Path $env:ProgramFiles 'antigravity\Antigravity.exe'
    }
}

if (-not (Test-Path $exe)) {
    $mode = 'none'
} else {
    try {
        $ver = [string](Get-Item $exe).VersionInfo.FileVersion
        # FileVersion can be "2.39.0.0"; keep only x.y.z for display.
        if ($ver -match '^(\d+\.\d+\.\d+)') { $ver = $Matches[1] }
        if (-not $ver) { throw 'empty FileVersion' }
        $v = [version]$ver
        # v2.39.0 is the first release that honours the OS system proxy.
        if ($v -ge [version]'2.39.0') { $mode = 'native' } else { $mode = 'hook' }
    } catch {
        # Cannot read version -> assume the old behaviour (inject the DLL).
        # Failing safe here means "still works on an old install".
        $mode = 'hook'
    }
}

if (-not $ver) { $ver = '-' }
Write-Host ("{0} {1}" -f $mode, $ver)
exit 0
