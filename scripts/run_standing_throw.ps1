[CmdletBinding()]
param(
    [string]$AthleteId = "athlete_001",
    [string]$SessionId = "session_001",
    [string]$Technique = "standing_power_position",
    [string]$VideoName = ""
)

$ErrorActionPreference = "Stop"

function Get-Setting {
    param(
        [string]$Value,
        [string]$Prompt,
        [string]$Default
    )

    if ([string]::IsNullOrWhiteSpace($Value)) {
        $Value = Read-Host "$Prompt [$Default]"
        if ([string]::IsNullOrWhiteSpace($Value)) {
            $Value = $Default
        }
    }

    if ($Value -notmatch '^[A-Za-z0-9_-]+$') {
        throw "$Prompt must contain only letters, numbers, underscores, or hyphens."
    }

    return $Value
}

$AthleteId = Get-Setting $AthleteId "Athlete ID" "athlete_001"
$SessionId = Get-Setting $SessionId "Session ID" "session_001"
$Technique = Get-Setting $Technique "Technique folder" "standing_power_position"

if ([string]::IsNullOrWhiteSpace($VideoName)) {
    $VideoName = Read-Host "Video filename (for example, throw_002.mp4)"
}
if ([string]::IsNullOrWhiteSpace($VideoName) -or $VideoName -match '[\\/:]') {
    throw "Enter only the video filename, not a folder path."
}
$VideoStem = [System.IO.Path]::GetFileNameWithoutExtension($VideoName)
if ($VideoStem -notmatch '^[A-Za-z0-9_-]+$') {
    throw "The video filename must use only letters, numbers, underscores, or hyphens."
}

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$AttemptFolder = Join-Path $ProjectRoot "data\athletes\$AthleteId\$SessionId\$Technique"
$RawFolder = Join-Path $AttemptFolder "raw"
$VideoExtensions = @(".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm")
$MatchingVideos = @(
    Get-ChildItem -LiteralPath $RawFolder -File |
        Where-Object {
            $_.BaseName -eq $VideoStem -and $VideoExtensions -contains $_.Extension.ToLowerInvariant()
        }
)

if ($MatchingVideos.Count -eq 0) {
    throw "No video named '$VideoName' found in $RawFolder. Copy the video there first."
}
if ($MatchingVideos.Count -gt 1) {
    throw "More than one video uses the filename stem '$VideoStem'. Give clips unique filenames."
}

$ConfigPath = Join-Path $AttemptFolder "annotations\$VideoStem.json"
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Pipeline = Join-Path $ProjectRoot "scripts\run_standing_throw_pipeline.py"
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Project Python environment not found: $Python"
}

Write-Host "Selected clip: $($MatchingVideos[0].Name)"
Write-Host "Attempt config: $ConfigPath"
& $Python $Pipeline --config $ConfigPath
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
