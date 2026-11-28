param(
    [ValidatePattern('^\d+\.\d+\.\d+(-[A-Za-z0-9.-]+)?$')]
    [string] $Version = '0.1.0',
    [string] $Python = 'python',
    [string] $OutputDirectory = (Join-Path $PSScriptRoot 'dist')
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$pyInstallerVersion = '6.22.3'
$appName = 'GTA-Chiaki-Controls'
$client = Join-Path $PSScriptRoot 'vgamepad\win\vigem\client\x64\ViGEmClient.dll'
$clientHash = '2BF0CB1D809039573C922737D298A1653D4DBC61408060FF45A9BCFDE82E97D2'
$docs = @('README.md', 'CHANGELOG.md', 'LICENSE-vgamepad.txt',
    'LICENSE-ViGEmClient.txt', 'THIRD_PARTY_NOTICES.md')

& $Python -c 'import platform, struct, sys; assert sys.platform == "win32" and platform.machine().upper() == "AMD64" and struct.calcsize("P") == 8 and sys.version_info[:2] == (3, 13), "Use Windows x64 Python 3.13."'
if ($LASTEXITCODE -ne 0) { throw 'Use Windows x64 Python 3.13.' }
if ((Get-FileHash -LiteralPath $client -Algorithm SHA256).Hash -ne $clientHash) {
    throw 'The vendored ViGEmClient.dll does not match the expected SHA-256.'
}

$tempBase = (Get-Item -LiteralPath ([IO.Path]::GetTempPath())).FullName.TrimEnd('\')
$work = Join-Path $tempBase ("gta-chiaki-build-" + [Guid]::NewGuid().ToString('N'))

try {
    $venv = Join-Path $work 'venv'
    & $Python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated build environment.' }

    $buildPython = Join-Path $venv 'Scripts\python.exe'
    & $buildPython -m pip --isolated --disable-pip-version-check install --require-virtualenv --index-url https://pypi.org/simple/ --only-binary=:all: "pyinstaller==$pyInstallerVersion"
    if ($LASTEXITCODE -ne 0) { throw 'Could not install PyInstaller in the build environment.' }

    $bundleRoot = Join-Path $work 'dist'
    $bundle = Join-Path $bundleRoot $appName
    $arguments = @(
        '-m', 'PyInstaller', '--clean', '--noconfirm', '--windowed', '--onedir', '--noupx',
        '--name', $appName, '--specpath', $work, '--distpath', $bundleRoot,
        '--workpath', (Join-Path $work 'build'),
        '--add-binary', "$client;vgamepad/win/vigem/client/x64",
        (Join-Path $PSScriptRoot 'controls.py')
    )
    & $buildPython @arguments
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller could not build the portable application.' }

    $bundledClient = Join-Path $bundle '_internal\vgamepad\win\vigem\client\x64\ViGEmClient.dll'
    if ((Get-FileHash -LiteralPath $bundledClient -Algorithm SHA256).Hash -ne $clientHash) {
        throw 'The bundled ViGEmClient.dll does not match the source DLL.'
    }

    $exe = Join-Path $bundle "$appName.exe"
    $check = Start-Process -FilePath $exe -ArgumentList '--bundle-check' -WindowStyle Hidden -PassThru
    if (-not $check.WaitForExit(30000)) {
        Stop-Process -Id $check.Id -ErrorAction SilentlyContinue
        throw 'The packaged startup check did not exit.'
    }
    if ($check.ExitCode -ne 0) { throw "The packaged startup check failed ($($check.ExitCode))." }

    foreach ($doc in $docs) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $doc) -Destination $bundle
    }
    $pythonBase = (& $buildPython -c 'import sys; print(sys.base_prefix)').Trim()
    Copy-Item -LiteralPath (Join-Path $pythonBase 'LICENSE.txt') -Destination (Join-Path $bundle 'LICENSE-Python.txt')
    $tclVersion = (& $buildPython -c 'import tkinter; print(tkinter.Tcl().eval("info patchlevel"))').Trim()
    $tkSeries = $tclVersion -replace '\.\d+$', ''
    Copy-Item -LiteralPath (Join-Path $pythonBase "tcl\tk$tkSeries\license.terms") -Destination (Join-Path $bundle 'LICENSE-Tk.txt')
    $tclLicense = Join-Path $pythonBase "tcl\tcl$tkSeries\license.terms"
    if (Test-Path -LiteralPath $tclLicense -PathType Leaf) {
        Copy-Item -LiteralPath $tclLicense -Destination (Join-Path $bundle 'LICENSE-Tcl.txt')
    } else {
        $tclTag = 'core-' + $tclVersion.Replace('.', '-')
        Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/tcltk/tcl/$tclTag/license.terms" -OutFile (Join-Path $bundle 'LICENSE-Tcl.txt')
    }
    Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/pyinstaller/pyinstaller/v$pyInstallerVersion/COPYING.txt" -OutFile (Join-Path $bundle 'LICENSE-PyInstaller.txt')

    $output = New-Item -ItemType Directory -Path $OutputDirectory -Force
    $artifact = Join-Path $output.FullName "$appName-v$Version-windows-x64"
    & $buildPython -c 'import shutil, sys; shutil.make_archive(sys.argv[1], "zip", sys.argv[2], sys.argv[3])' $artifact $bundleRoot $appName
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the portable ZIP.' }
    $zip = "$artifact.zip"
    $sha256 = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -LiteralPath "$zip.sha256" -Value "$sha256  $(Split-Path -Leaf $zip)" -Encoding Ascii
    Write-Output $zip
} finally {
    if (Test-Path -LiteralPath $work -PathType Container) {
        $resolvedWork = (Resolve-Path -LiteralPath $work).ProviderPath
        if ((Split-Path -Parent $resolvedWork) -eq $tempBase -and (Split-Path -Leaf $resolvedWork) -match '^gta-chiaki-build-[0-9a-f]{32}$') {
            Remove-Item -LiteralPath $resolvedWork -Recurse -Force
        }
    }
}
