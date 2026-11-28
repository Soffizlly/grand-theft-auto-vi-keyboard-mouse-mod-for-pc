param(
    [Parameter(Mandatory)]
    [string] $OutputFile
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$revision = 'cb8c9f47870fcf661be22f38f354eb96e2123e88'
$archiveHash = '02B5E31149D6A064183807CB48FAFD3F600F5842E5DA4C1BE0C8A2A649C62844'
$output = [IO.Path]::GetFullPath($OutputFile)
$tempDirectory = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).ProviderPath.TrimEnd('\')
$work = Join-Path $tempDirectory ("gta-vigem-arm64-" + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null

try {
    $archive = Join-Path $work 'sdk.zip'
    Invoke-WebRequest -Uri "https://codeload.github.com/nefarius/ViGEmClient/zip/$revision" -OutFile $archive
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $archiveHash) {
        throw 'The ViGEmClient SDK archive does not match the pinned SHA-256.'
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $work
    $sdk = Join-Path $work "ViGEmClient-$revision"

    # Match the extended-report entry point expected by the vendored vgamepad.
    $shim = Join-Path $work 'ds4-pointer.cpp'
    $shimSource = @"
#include <Windows.h>
#include <ViGEm/Client.h>

extern "C" VIGEM_API VIGEM_ERROR vigem_target_ds4_update_ex_ptr(
    PVIGEM_CLIENT client, PVIGEM_TARGET target, const DS4_REPORT_EX* report
) {
    if (report == nullptr) {
        return VIGEM_ERROR_INVALID_PARAMETER;
    }
    return vigem_target_ds4_update_ex(client, target, *report);
}
"@
    Set-Content -LiteralPath $shim -Value $shimSource -Encoding Ascii

    $vswhere = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
    $visualStudio = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.ARM64 -property installationPath
    if ($LASTEXITCODE -ne 0 -or -not $visualStudio) { throw 'The Visual Studio ARM64 C++ tools are unavailable.' }
    $devShell = Join-Path $visualStudio 'Common7\Tools\Launch-VsDevShell.ps1'
    & $devShell -Arch arm64 -HostArch arm64 -SkipAutomaticLocation

    $dll = Join-Path $work 'ViGEmClient.dll'
    Push-Location $work
    try {
        & cl.exe /nologo /LD /MT /EHsc /O2 /DWIN32_LEAN_AND_MEAN /DVIGEM_DYNAMIC /DVIGEM_EXPORTS /DNDEBUG /DUNICODE /D_UNICODE "/I$sdk\include" "$sdk\src\ViGEmClient.cpp" $shim /link /MACHINE:ARM64 "/OUT:$dll" setupapi.lib
        if ($LASTEXITCODE -ne 0) { throw 'Could not build the ARM64 ViGEmClient library.' }
        & dumpbin.exe /headers $dll | Select-String -SimpleMatch 'AA64 machine (ARM64)'
        if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the ARM64 client library.' }
    } finally {
        Pop-Location
    }
    Copy-Item -LiteralPath $dll -Destination $output -Force
} finally {
    if (Test-Path -LiteralPath $work -PathType Container) {
        $resolvedWork = (Resolve-Path -LiteralPath $work).ProviderPath
        if ((Split-Path -Parent $resolvedWork) -eq $tempDirectory -and (Split-Path -Leaf $resolvedWork) -match '^gta-vigem-arm64-[0-9a-f]{32}$') {
            Remove-Item -LiteralPath $resolvedWork -Recurse -Force
        }
    }
}
