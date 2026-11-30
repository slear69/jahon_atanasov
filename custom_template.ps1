<#
.SYNOPSIS
Runs a saved Setup Launcher custom template.

.DESCRIPTION
Validates a saved template and offers to install its selected apps and VS Code
extensions, then apply its VS Code and Windows Terminal settings.

.PARAMETER ProfilePath
Path to the JSON template created by Setup Launcher.

.NOTES
Templates are limited to the app, extension, and theme choices supported by
Setup Launcher. Existing VS Code and Windows Terminal settings are backed up
with a .bak suffix before they are changed.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$ProfilePath
)

$ErrorActionPreference = "Stop"

$allowedPackages = @(
    "Microsoft.VisualStudio.Community",
    "Microsoft.VisualStudioCode",
    "Git.Git",
    "Python.Python.3.13",
    "Microsoft.WindowsTerminal",
    "Microsoft.PowerShell",
    "OpenJS.NodeJS.LTS"
)
$allowedExtensions = @(
    "donjayamanne.python-extension-pack",
    "eamodio.gitlens",
    "ms-dotnettools.csdevkit"
)
$allowedThemes = @(
    "Default Dark+",
    "Default Light+",
    "Default Dark Modern",
    "Default Light Modern",
    "Visual Studio Dark",
    "Visual Studio Light",
    "Monokai",
    "Monokai Dimmed",
    "Solarized Dark",
    "Solarized Light",
    "Quiet Light",
    "Abyss"
)

if (-not (Test-Path -LiteralPath $ProfilePath -PathType Leaf)) {
    throw "Template file was not found: $ProfilePath"
}

$templateProfile = Get-Content -LiteralPath $ProfilePath -Raw | ConvertFrom-Json
if ($templateProfile.version -ne 1 -or [string]::IsNullOrWhiteSpace($templateProfile.name)) {
    throw "The selected template has an unsupported format."
}
foreach ($packageId in @($templateProfile.packages)) {
    if ($packageId -notin $allowedPackages) {
        throw "Template contains an unsupported package: $packageId"
    }
}
foreach ($extensionId in @($templateProfile.extensions)) {
    if ($extensionId -notin $allowedExtensions) {
        throw "Template contains an unsupported VS Code extension: $extensionId"
    }
}
$settings = $templateProfile.settings
if (
    $settings.theme -notin $allowedThemes -or
    $settings.fontSize -lt 8 -or $settings.fontSize -gt 40 -or
    $settings.terminalFontSize -lt 8 -or $settings.terminalFontSize -gt 40
) {
    throw "Template contains invalid editor settings."
}

function Confirm-TemplateAction {
    param([Parameter(Mandatory = $true)][string]$Message)

    $answer = Read-Host "$Message [Y/N]"
    return $answer.Trim() -match "^[Yy]"
}

function Ensure-JsonFile {
    param([Parameter(Mandatory = $true)][string]$Path)

    $parent = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    if (-not (Test-Path -LiteralPath $Path)) {
        Set-Content -LiteralPath $Path -Value "{}" -Encoding utf8
    }
}

function Set-JsonProperty {
    param(
        [Parameter(Mandatory = $true)][object]$Object,
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][object]$Value
    )

    $Object | Add-Member -MemberType NoteProperty -Name $Name -Value $Value -Force
}

Write-Host "Custom setup template: $($templateProfile.name)" -ForegroundColor Cyan

if (@($templateProfile.packages).Count -gt 0 -and (Confirm-TemplateAction "Install selected apps?")) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget is unavailable. Install App Installer from the Microsoft Store."
    }

    foreach ($packageId in @($templateProfile.packages)) {
        $listing = @(& winget list --id $packageId --exact --accept-source-agreements 2>&1)
        $exitCode = $LASTEXITCODE
        $listingText = $listing -join "`n"
        $escapedId = [regex]::Escape($packageId)
        if ($listingText -match "(?i)(?<![\w.+-])$escapedId(?![\w.+-])") {
            Write-Host "$packageId is already installed." -ForegroundColor Green
            continue
        }
        if ($exitCode -ne 0 -and $listingText -notmatch "(?i)no installed package found") {
            throw "Could not check whether $packageId is installed. winget returned exit code $exitCode."
        }
        Write-Host "Installing $packageId..."
        & winget install --id $packageId --exact --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) {
            Write-Host "winget could not install $packageId (exit code $LASTEXITCODE)." -ForegroundColor Red
        }
        else {
            Write-Host "$packageId installed." -ForegroundColor Green
        }
    }
}

if (@($templateProfile.extensions).Count -gt 0 -and (Confirm-TemplateAction "Install selected VS Code extensions?")) {
    if (-not (Get-Command code -ErrorAction SilentlyContinue)) {
        throw "The 'code' command was not found. Install VS Code and enable its command-line tools."
    }

    foreach ($extensionId in @($templateProfile.extensions)) {
        $installedExtensions = @(& code --list-extensions 2>&1)
        if ($installedExtensions -contains $extensionId) {
            Write-Host "$extensionId is already installed." -ForegroundColor Green
            continue
        }
        & code --install-extension $extensionId
        if ($LASTEXITCODE -ne 0) {
            Write-Host "VS Code could not install $extensionId (exit code $LASTEXITCODE)." -ForegroundColor Red
        }
        else {
            Write-Host "$extensionId installed." -ForegroundColor Green
        }
    }
}

if (Confirm-TemplateAction "Apply the selected VS Code and Windows Terminal settings?") {
    $vsCodePath = Join-Path $env:APPDATA "Code\User\settings.json"
    Ensure-JsonFile -Path $vsCodePath
    Copy-Item -LiteralPath $vsCodePath -Destination "$vsCodePath.bak" -Force
    $vsCodeSettings = Get-Content -LiteralPath $vsCodePath -Raw | ConvertFrom-Json
    Set-JsonProperty -Object $vsCodeSettings -Name "workbench.colorTheme" -Value $settings.theme
    Set-JsonProperty -Object $vsCodeSettings -Name "editor.fontSize" -Value ([int]$settings.fontSize)
    $vsCodeSettings | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $vsCodePath -Encoding utf8
    Write-Host "VS Code settings updated; a .bak backup was created." -ForegroundColor Green

    $terminalPath = Join-Path $env:LOCALAPPDATA "Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json"
    if (Test-Path -LiteralPath $terminalPath) {
        Copy-Item -LiteralPath $terminalPath -Destination "$terminalPath.bak" -Force
        $terminalSettings = Get-Content -LiteralPath $terminalPath -Raw | ConvertFrom-Json
        if (-not $terminalSettings.profiles) {
            Set-JsonProperty -Object $terminalSettings -Name "profiles" -Value ([PSCustomObject]@{})
        }
        if (-not $terminalSettings.profiles.defaults) {
            Set-JsonProperty -Object $terminalSettings.profiles -Name "defaults" -Value ([PSCustomObject]@{})
        }
        Set-JsonProperty -Object $terminalSettings.profiles.defaults -Name "font" -Value (
            [PSCustomObject]@{ size = [int]$settings.terminalFontSize; face = "Cascadia Code" }
        )
        Set-JsonProperty -Object $terminalSettings.profiles.defaults -Name "copyOnSelect" -Value $true
        Set-JsonProperty -Object $terminalSettings.profiles.defaults -Name "opacity" -Value 0.85
        $terminalSettings | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $terminalPath -Encoding utf8
        Write-Host "Windows Terminal settings updated; a .bak backup was created." -ForegroundColor Green
    }
    else {
        Write-Host "Windows Terminal settings were not found; skipped that part." -ForegroundColor Yellow
    }
}

Write-Host "Custom template run complete." -ForegroundColor Green
