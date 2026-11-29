param(
    [ValidatePattern('^\d+\.\d+\.\d+(-[A-Za-z0-9.-]+)?$')]
    [string] $Version = (Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'version.txt')).Trim(),
    [string] $Python = 'python',
    [string] $OutputDirectory = (Join-Path $PSScriptRoot 'dist'),
    [switch] $Installer,
    [string] $InnoSetup,
    [ValidateSet('x64', 'arm64')]
    [string] $Architecture = 'x64',
    [string] $ClientDll
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$pyInstallerVersion = '6.22.3'
$appName = 'GTA-Chiaki-Controls'
$Architecture = $Architecture.ToLowerInvariant()
$target = @{
    x64 = @{ Python = 'win-amd64'; Machine = 0x8664 }
    arm64 = @{ Python = 'win-arm64'; Machine = 0xAA64 }
}[$Architecture]
$x64ClientHash = '2BF0CB1D809039573C922737D298A1653D4DBC61408060FF45A9BCFDE82E97D2'
$docs = @('README.md', 'CHANGELOG.md', 'LICENSE-vgamepad.txt',
    'LICENSE-ViGEmClient.txt', 'THIRD_PARTY_NOTICES.md')

function Get-PeMachine([string] $Path) {
    $reader = [IO.BinaryReader]::new([IO.File]::OpenRead($Path))
    try {
        if ($reader.BaseStream.Length -lt 64 -or $reader.ReadUInt16() -ne 0x5A4D) {
            throw "Invalid PE file: $Path"
        }
        $reader.BaseStream.Position = 0x3C
        $offset = $reader.ReadUInt32()
        if ($offset -lt 64 -or $offset -gt ($reader.BaseStream.Length - 6)) {
            throw "Invalid PE header offset: $Path"
        }
        $reader.BaseStream.Position = $offset
        if ($reader.ReadUInt32() -ne 0x00004550) { throw "Invalid PE signature: $Path" }
        return $reader.ReadUInt16()
    } finally {
        $reader.Dispose()
    }
}

function Find-InnoSetup([string] $RequestedPath) {
    # Files from the signed, immutable Inno Setup 6.7.3 release.
    $compilerHash = '0A8757031B33777E4C9CBFFEE40F11A5062B36D25CBE144C1DB73B6102B80AD7'
    $engineHash = '85A1E3090D3A5B85319F001B7C8F9ECFAD45F37EFF030A67BBE29EF58B7AA2C3'
    if ($RequestedPath) {
        $candidates = @($RequestedPath)
    } else {
        $candidates = @(
            Get-Command 'ISCC.exe' -CommandType Application -ErrorAction SilentlyContinue |
                Select-Object -ExpandProperty Source
            Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Inno Setup 6\ISCC.exe'
            Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe'
            Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'
        )
    }
    foreach ($candidate in $candidates) {
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        $compiler = Get-Item -LiteralPath $candidate
        $engine = Join-Path $compiler.DirectoryName 'ISCmplr.dll'
        if ((Test-Path -LiteralPath $engine -PathType Leaf) -and
            (Get-FileHash -LiteralPath $compiler.FullName -Algorithm SHA256).Hash -eq $compilerHash -and
            (Get-FileHash -LiteralPath $engine -Algorithm SHA256).Hash -eq $engineHash) {
            return $compiler.FullName
        }
    }
    throw 'Get official Inno Setup 6.7.3 from https://github.com/jrsoftware/issrc/releases/tag/is-6_7_3 and pass -InnoSetup with the path to ISCC.exe.'
}

if ($Architecture -eq 'arm64' -and $Installer) {
    throw 'ARM64 builds can only produce the portable ZIP. Omit -Installer.'
}

$checkNativePython = @'
import ctypes as ct
import sys
from sysconfig import get_platform

platform, machine = sys.argv[1:]
if sys.platform != "win32" or sys.version_info[:2] != (3, 13) or get_platform() != platform:
    raise SystemExit(f"Use the {platform} build of Python 3.13.")

kernel = ct.WinDLL("kernel32", use_last_error=True)
kernel.GetCurrentProcess.restype = ct.c_void_p
query = kernel.IsWow64Process2
query.argtypes = (ct.c_void_p, ct.POINTER(ct.c_ushort), ct.POINTER(ct.c_ushort))
query.restype = ct.c_int
process_machine, native_machine = ct.c_ushort(), ct.c_ushort()
if not query(kernel.GetCurrentProcess(), ct.byref(process_machine), ct.byref(native_machine)):
    raise ct.WinError(ct.get_last_error())
if process_machine.value or native_machine.value != int(machine):
    raise SystemExit(f"Run the {platform} build on native Windows hardware.")
'@
& $Python -c $checkNativePython $target.Python ([string] $target.Machine)
if ($LASTEXITCODE -ne 0) { throw "Use native Windows $Architecture Python 3.13." }

$client = if ($ClientDll) {
    (Get-Item -LiteralPath $ClientDll).FullName
} else {
    Join-Path $PSScriptRoot "vgamepad\win\vigem\client\$Architecture\ViGEmClient.dll"
}
if (-not (Test-Path -LiteralPath $client -PathType Leaf)) {
    throw "Provide the Windows $Architecture ViGEmClient.dll path with -ClientDll."
}
if ((Get-PeMachine $client) -ne $target.Machine) {
    throw "ViGEmClient.dll does not target Windows $Architecture."
}
$clientHash = (Get-FileHash -LiteralPath $client -Algorithm SHA256).Hash
if ($Architecture -eq 'x64' -and $clientHash -ne $x64ClientHash) {
    throw 'The x64 ViGEmClient.dll does not match the expected SHA-256.'
}
$compiler = if ($Installer) { Find-InnoSetup $InnoSetup }

$tempBase = (Get-Item -LiteralPath ([IO.Path]::GetTempPath())).FullName.TrimEnd('\')
$work = Join-Path $tempBase ("gta-chiaki-build-" + [Guid]::NewGuid().ToString('N'))

try {
    $venv = Join-Path $work 'venv'
    & $Python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated build environment.' }

    $buildPython = Join-Path $venv 'Scripts\python.exe'
    & $buildPython -m pip --isolated --disable-pip-version-check install --require-virtualenv --index-url https://pypi.org/simple/ --only-binary=:all: "pyinstaller==$pyInstallerVersion"
    if ($LASTEXITCODE -ne 0) { throw 'Could not install PyInstaller in the build environment.' }

    $buildClient = Join-Path $work 'ViGEmClient.dll'
    Copy-Item -LiteralPath $client -Destination $buildClient
    $buildVersion = Join-Path $work 'version.txt'
    Set-Content -LiteralPath $buildVersion -Value $Version -Encoding Ascii
    $bundleRoot = Join-Path $work 'dist'
    $bundle = Join-Path $bundleRoot $appName
    $arguments = @(
        '-m', 'PyInstaller', '--clean', '--noconfirm', '--windowed', '--onedir', '--noupx',
        '--name', $appName, '--specpath', $work, '--distpath', $bundleRoot,
        '--workpath', (Join-Path $work 'build'),
        '--add-binary', "$buildClient;vgamepad/win/vigem/client/$Architecture",
        '--add-data', "$buildVersion;.",
        (Join-Path $PSScriptRoot 'controls.py')
    )
    $previousPyInstallerCache = $env:PYINSTALLER_CONFIG_DIR
    Push-Location -LiteralPath $PSScriptRoot
    try {
        $env:PYINSTALLER_CONFIG_DIR = Join-Path $work 'pyinstaller-cache'
        & $buildPython @arguments
        if ($LASTEXITCODE -ne 0) { throw 'PyInstaller could not build the portable application.' }
    } finally {
        $env:PYINSTALLER_CONFIG_DIR = $previousPyInstallerCache
        Pop-Location
    }

    $bundledClient = Join-Path $bundle "_internal\vgamepad\win\vigem\client\$Architecture\ViGEmClient.dll"
    if ((Get-PeMachine $bundledClient) -ne $target.Machine -or
        (Get-FileHash -LiteralPath $bundledClient -Algorithm SHA256).Hash -ne $clientHash) {
        throw 'The bundled ViGEmClient.dll does not match the source DLL and target architecture.'
    }

    $exe = Join-Path $bundle "$appName.exe"
    if ((Get-PeMachine $exe) -ne $target.Machine) {
        throw "The bundled executable does not target Windows $Architecture."
    }
    Write-Output "Verified Windows $Architecture executable and bundled ViGEmClient.dll SHA-256: $clientHash"
    $checkLog = Join-Path $work 'bundle-check.log'
    $previousCheckLog = $env:GTA_BUNDLE_CHECK_LOG
    try {
        $env:GTA_BUNDLE_CHECK_LOG = $checkLog
        $check = Start-Process -FilePath $exe -ArgumentList '--bundle-check' -WindowStyle Hidden -PassThru
        $exited = $check.WaitForExit(30000)
        if (-not $exited) { Stop-Process -Id $check.Id -ErrorAction SilentlyContinue }
        if (-not $exited -or $check.ExitCode -ne 0) {
            if (Test-Path -LiteralPath $checkLog) {
                Get-Content -LiteralPath $checkLog
            } else {
                Write-Output 'The bundled executable did not reach the Python entry point.'
            }
            if (-not $exited) { throw 'The packaged startup check did not exit.' }
            throw "The packaged startup check failed ($($check.ExitCode))."
        }
    } finally {
        $env:GTA_BUNDLE_CHECK_LOG = $previousCheckLog
    }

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

    $artifactName = "$appName-v$Version-windows-$Architecture"
    if ($Installer) {
        $driverUrl = 'https://github.com/nefarius/ViGEmBus/releases/download/v1.22.0/ViGEmBus_1.22.0_x64_x86_arm64.exe'
        # SHA-256 published by the Microsoft WinGet package ViGEm.ViGEmBus 1.22.0.
        $driverHash = '89220A7865076B342892F98865F3499FB7C4CFD673159E89D352C360FD014C6A'
        $driver = Join-Path $work 'ViGEmBus-1.22.0.exe'
        Invoke-WebRequest -UseBasicParsing -Uri $driverUrl -OutFile $driver
        if ((Get-FileHash -LiteralPath $driver -Algorithm SHA256).Hash -ne $driverHash) {
            throw 'The ViGEmBus installer does not match the expected SHA-256.'
        }
        $signature = Get-AuthenticodeSignature -LiteralPath $driver
        if ($signature.Status -ne 'Valid' -or -not $signature.SignerCertificate -or
            $signature.SignerCertificate.Subject -notmatch '^CN=Nefarius Software Solutions e[.]U[.],') {
            throw 'The ViGEmBus installer does not have a valid Nefarius signature.'
        }

        $compiledSetupDir = Join-Path $work 'setup'
        New-Item -ItemType Directory -Path $compiledSetupDir | Out-Null
        $setupName = "$artifactName-setup"
        $fileVersion = $Version.Split('-')[0]
        & $compiler "/DAppVersion=$Version" "/DFileVersion=$fileVersion" "/DBundleDir=$bundle" `
            "/DDriverPath=$driver" "/DSetupName=$setupName" "/O$compiledSetupDir" `
            (Join-Path $PSScriptRoot 'installer\setup.iss')
        if ($LASTEXITCODE -ne 0) { throw 'Inno Setup could not build the installer.' }
    }

    $output = New-Item -ItemType Directory -Path $OutputDirectory -Force
    $artifact = Join-Path $output.FullName $artifactName
    & $buildPython -c 'import shutil, sys; shutil.make_archive(sys.argv[1], "zip", sys.argv[2], sys.argv[3])' $artifact $bundleRoot $appName
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the portable ZIP.' }
    $artifacts = @("$artifact.zip")
    if ($Installer) {
        $setup = Join-Path $output.FullName "$setupName.exe"
        Copy-Item -LiteralPath (Join-Path $compiledSetupDir "$setupName.exe") -Destination $setup
        $artifacts += $setup
    }
    foreach ($file in $artifacts) {
        $sha256 = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
        Set-Content -LiteralPath "$file.sha256" -Value "$sha256  $(Split-Path -Leaf $file)" -Encoding Ascii
        Write-Output $file
    }
} finally {
    if (Test-Path -LiteralPath $work -PathType Container) {
        $resolvedWork = (Resolve-Path -LiteralPath $work).ProviderPath
        if ((Split-Path -Parent $resolvedWork) -eq $tempBase -and (Split-Path -Leaf $resolvedWork) -match '^gta-chiaki-build-[0-9a-f]{32}$') {
            Remove-Item -LiteralPath $resolvedWork -Recurse -Force
        }
    }
}
