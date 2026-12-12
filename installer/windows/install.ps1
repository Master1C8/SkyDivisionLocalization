param(
    [Parameter(Mandatory = $true)][string]$BaseDirectory,
    [Parameter(Mandatory = $true)][string]$StatusFile,
    [Parameter(Mandatory = $true)][string]$GamePathFile,
    [string]$GamePath,
    [string]$OutputDirectory = (Join-Path $env:LOCALAPPDATA "VN Revival\Sky Division")
)

$ErrorActionPreference = "Stop"
$Utf8 = New-Object System.Text.UTF8Encoding($false)

function File-Digest([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Checked-Path([string]$Root, [string]$Relative) {
    if ($Relative -notmatch '^[^:/\\]+(?:/[^:/\\]+)*$') {
        throw "Invalid package path: $Relative"
    }
    $Path = $Root
    foreach ($Part in $Relative.Split('/')) {
        if ($Part -eq '.' -or $Part -eq '..' -or $Part.TrimEnd([char[]]". ") -ne $Part) {
            throw "Invalid package path: $Relative"
        }
        $Path = Join-Path $Path $Part
        $Item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
        if ($Item -and ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Unexpected link in game or payload: $Relative"
        }
    }
    return $Path
}

function Test-PinnedFiles([string]$Root, $Files, $Overrides) {
    foreach ($Entry in $Files.PSObject.Properties) {
        $Path = Checked-Path $Root $Entry.Name
        $Override = if ($Overrides) { $Overrides.PSObject.Properties[$Entry.Name] }
        $Expected = if ($Override) { $Override.Value } else { $Entry.Value }
        if (!(Test-Path -LiteralPath $Path -PathType Leaf) -or (File-Digest $Path) -ne $Expected) {
            return $false
        }
    }
    return $true
}

function Test-GameFolder([string]$Root) {
    if (!$Root -or !(Test-Path -LiteralPath $Root -PathType Container)) {
        return $false
    }
    return (Test-Path -LiteralPath (Join-Path $Root "skydivision.exe") -PathType Leaf)
}

function Find-GameFolder($Config) {
    if ($GamePath) {
        if (!(Test-GameFolder $GamePath)) { throw "Choose the folder that contains skydivision.exe." }
        return (Get-Item -LiteralPath $GamePath).FullName
    }

    $Downloads = Join-Path $env:USERPROFILE "Downloads"
    $Nearby = @(
        $BaseDirectory
        (Split-Path -Parent $BaseDirectory)
        (Join-Path $Downloads "skydivision-18-pc")
        (Join-Path (Split-Path -Parent $BaseDirectory) "skydivision-18-pc")
    )
    $Steam = (Get-ItemProperty "HKCU:\Software\Valve\Steam" -Name SteamPath -ErrorAction SilentlyContinue).SteamPath
    if ($Steam) {
        $Libraries = @($Steam)
        $Vdf = Join-Path $Steam "steamapps\libraryfolders.vdf"
        if (Test-Path -LiteralPath $Vdf -PathType Leaf) {
            foreach ($Match in [regex]::Matches([IO.File]::ReadAllText($Vdf), '"path"\s+"([^"]+)"')) {
                $Libraries += $Match.Groups[1].Value.Replace('\\', '\')
            }
        }
        foreach ($Library in $Libraries) {
            $Nearby += Join-Path $Library "steamapps\common\Sky division"
        }
    }
    $Expected = $Config.baseFiles.PSObject.Properties["game/options.rpy"].Value
    foreach ($Candidate in ($Nearby | Select-Object -Unique)) {
        if (!(Test-GameFolder $Candidate)) { continue }
        $Options = Checked-Path $Candidate "game/options.rpy"
        if ((Test-Path -LiteralPath $Options -PathType Leaf) -and (File-Digest $Options) -eq $Expected) {
            return (Get-Item -LiteralPath $Candidate).FullName
        }
    }
    return $null
}

function Test-Installed([string]$Root, $Config, $FileOverrides) {
    $Receipt = Checked-Path $Root "VNRevivalInstall.sha256"
    if (!(Test-GameFolder $Root) -or !(Test-Path -LiteralPath $Receipt -PathType Leaf)) { return $false }
    if ([IO.File]::ReadAllText($Receipt) -ne $Config.archiveSHA256) { return $false }
    foreach ($Relative in $Config.removals) {
        if (Test-Path -LiteralPath (Checked-Path $Root $Relative)) { return $false }
    }
    if ((File-Digest (Checked-Path $Root "skydivision.exe")) -ne $Config.baseFiles."skydivision.exe") {
        return $false
    }
    return (Test-PinnedFiles $Root $Config.files $FileOverrides)
}

function Assert-SupportedSource([string]$Root, $Config, $BaseOverrides) {
    if (!(Test-PinnedFiles $Root $Config.baseFiles $BaseOverrides)) {
        throw "This game folder differs from the supported Sky Division 18 PC build."
    }
    foreach ($Entry in $Config.files.PSObject.Properties) {
        if (!$Config.baseFiles.PSObject.Properties[$Entry.Name] -and
            (Test-Path -LiteralPath (Checked-Path $Root $Entry.Name))) {
            throw "A different mod already provides $($Entry.Name). Choose a clean copy of Sky Division 18."
        }
    }
}

function Install-Game($Config, [string]$Archive) {
    if ((File-Digest $Archive) -ne $Config.archiveSHA256) { throw "The language archive failed its checksum." }
    $OutputRoot = [IO.Path]::GetFullPath($OutputDirectory)
    $Destination = Join-Path $OutputRoot "Sky Division 18 $($Config.archiveSHA256.Substring(0, 12))"
    $SteamDestination = "$Destination Steam"
    $Source = Find-GameFolder $Config
    $Steam = $false
    if ($Source) {
        $Screens = Checked-Path $Source "game/screens.rpy"
        $Steam = (Test-Path -LiteralPath $Screens -PathType Leaf) -and
            (File-Digest $Screens) -eq $Config.steam.baseFileOverrides."game/screens.rpy"
    } elseif (!(Test-Path -LiteralPath $Destination)) {
        $Steam = Test-Path -LiteralPath $SteamDestination
    }
    $BaseOverrides = $null
    $FileOverrides = $null
    if ($Steam) {
        $Destination = $SteamDestination
        $BaseOverrides = $Config.steam.baseFileOverrides
        $FileOverrides = $Config.steam.fileOverrides
    }
    if (Test-Path -LiteralPath $Destination) {
        $Existing = Get-Item -LiteralPath $Destination -Force
        if (($Existing.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            !(Test-Installed $Destination $Config $FileOverrides)) {
            throw "A different or incomplete installation already exists at $Destination."
        }
        return $Destination
    }

    if (!$Source) { throw "Choose the original Sky Division 18 folder containing skydivision.exe." }
    Assert-SupportedSource $Source $Config $BaseOverrides
    $SteamScreens = Join-Path (Split-Path -Parent $Archive) "SteamScreens.rpy"
    if ($Steam -and (File-Digest $SteamScreens) -ne $FileOverrides."game/screens.rpy") {
        throw "The Steam menu file failed its checksum."
    }
    if ($OutputRoot -eq $Source -or $OutputRoot.StartsWith($Source.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "The destination must be outside the original game directory."
    }
    [void][IO.Directory]::CreateDirectory($OutputRoot)
    $Stage = Join-Path $OutputRoot (".install-" + [Guid]::NewGuid().ToString("N"))
    [void][IO.Directory]::CreateDirectory($Stage)
    $Game = Join-Path $Stage "game-copy"
    $Payload = Join-Path $Stage "payload"
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($Archive, $Payload)
        if (!(Test-PinnedFiles $Payload $Config.files)) { throw "An extracted language file failed its checksum." }

        $Copy = Join-Path $env:SystemRoot "System32\robocopy.exe"
        & $Copy $Source $Game /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD (Join-Path $Source "game\saves") | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "Windows could not copy the original game (robocopy $LASTEXITCODE)." }
        Assert-SupportedSource $Game $Config $BaseOverrides

        foreach ($Relative in $Config.removals) {
            Remove-Item -LiteralPath (Checked-Path $Game $Relative)
        }
        foreach ($Entry in $Config.files.PSObject.Properties) {
            $File = Checked-Path $Payload $Entry.Name
            if ($Steam -and $Entry.Name -eq "game/screens.rpy") { $File = $SteamScreens }
            $Target = Checked-Path $Game $Entry.Name
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Target))
            [IO.File]::Copy($File, $Target, $true)
        }
        $Receipt = Checked-Path $Game "VNRevivalInstall.sha256"
        if (Test-Path -LiteralPath $Receipt) { throw "Unexpected existing installation receipt in the source game." }
        [IO.File]::WriteAllText($Receipt, $Config.archiveSHA256, $Utf8)
        if (!(Test-Installed $Game $Config $FileOverrides)) { throw "The staged installation could not be verified." }
        try {
            [IO.Directory]::Move($Game, $Destination)
        } catch {
            if (!(Test-Path -LiteralPath $Destination)) { throw }
            $Existing = Get-Item -LiteralPath $Destination -Force
            if (($Existing.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
                !(Test-Installed $Destination $Config $FileOverrides)) { throw }
        }
        return $Destination
    } finally {
        Remove-Item -LiteralPath $Stage -Force -Recurse -ErrorAction SilentlyContinue
    }
}

try {
    $Resources = Join-Path $BaseDirectory "Resources"
    $Config = Get-Content -LiteralPath (Join-Path $Resources "PackageConfig.json") -Raw | ConvertFrom-Json
    $Installed = Install-Game $Config (Join-Path $Resources "Languages.zip")
    [IO.File]::WriteAllText($GamePathFile, $Installed, $Utf8)
    exit 0
} catch {
    [IO.File]::WriteAllText($StatusFile, $_.Exception.Message, $Utf8)
    exit 1
}
