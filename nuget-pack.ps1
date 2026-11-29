<#
.SYNOPSIS
    Builds and packs the KeePass NuGet package (.nupkg) and symbol package (.snupkg),
    stripping disallowed icon files from the .snupkg so NuGet.org accepts it.
#>

[CmdletBinding()]
param(
    [string]$ProjectPath = "KeePass\KeePass_N48.csproj",
    [string]$Configuration = "Debug",
    [string]$OutputDirectory = ".",
    [switch]$NoBuild
)

$ErrorActionPreference = "Stop"

# 1. Clean up any leftover packages in the output directory
Get-ChildItem -Path $OutputDirectory -Filter "KeePass.*.nupkg" | Remove-Item -Force
Get-ChildItem -Path $OutputDirectory -Filter "KeePass.*.snupkg" | Remove-Item -Force

# 2. Build (unless -NoBuild is set) and pack both .nupkg and .snupkg with Portable PDBs
$packArgs = @(
    "pack", $ProjectPath,
    "-Properties", "Configuration=$Configuration;DebugType=portable",
    "-Symbols",
    "-SymbolPackageFormat", "snupkg",
    "-OutputDirectory", $OutputDirectory
)

if (-not $NoBuild) {
    $packArgs += "-Build"
    Write-Host "Building and packing $ProjectPath ($Configuration)..." -ForegroundColor Cyan
}
else {
    Write-Host "Packing $ProjectPath ($Configuration) without building..." -ForegroundColor Cyan
}

& nuget @packArgs

if ($LASTEXITCODE -ne 0) {
    throw "nuget pack failed with exit code $LASTEXITCODE"
}

# 3. Strip disallowed files (e.g., .png icons) from the .snupkg archive
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$snupkgs = Get-ChildItem -Path $OutputDirectory -Filter "*.snupkg"
if (-not $snupkgs) {
    throw "No .snupkg file was generated."
}

foreach ($snupkg in $snupkgs) {
    Write-Host "Cleaning disallowed entries from $($snupkg.Name)..." -ForegroundColor Cyan
    $zip = [System.IO.Compression.ZipFile]::Open($snupkg.FullName, [System.IO.Compression.ZipArchiveMode]::Update)
    try {
        # NuGet.org only allows .pdb, .nuspec, .xml, .psmdcp, .rels, and .p7s in .snupkg
        $allowedExtensions = @(".pdb", ".nuspec", ".xml", ".psmdcp", ".rels", ".p7s")
        $entriesToRemove = @($zip.Entries | Where-Object {
            $ext = [System.IO.Path]::GetExtension($_.Name).ToLowerInvariant()
            $allowedExtensions -notcontains $ext
        })

        foreach ($entry in $entriesToRemove) {
            Write-Host "  Removing: $($entry.FullName)" -ForegroundColor Yellow
            $entry.Delete()
        }
    }
    finally {
        $zip.Dispose()
    }
}

Write-Host "Pack completed successfully." -ForegroundColor Green
