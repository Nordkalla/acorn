$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

Write-Host "Installing Acorn..."

if (!(Test-Path ".venv-windows\Scripts\python.exe")) {
    & py -3.13 -m venv .venv-windows
    if ($LASTEXITCODE -ne 0) {
        throw "Python environment creation failed."
    }
}

$python = Join-Path $PSScriptRoot ".venv-windows\Scripts\python.exe"

& $python -m pip install -r requirements-windows.txt

if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed."
}

& $python -m py_compile acorn.pyw acorn_library.py acorn_tasks.py

if ($LASTEXITCODE -ne 0) {
    throw "Python validation failed."
}

$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

if (!(Test-Path $compiler)) {
    throw "Windows C# compiler not found."
}

& $compiler `
    /nologo `
    /target:winexe `
    /platform:anycpu `
    /reference:System.Windows.Forms.dll `
    /win32icon:assets\acorn.ico `
    /out:Acorn.exe `
    AcornLauncher.cs

if ($LASTEXITCODE -ne 0) {
    throw "Launcher compilation failed."
}

Write-Host ""
Write-Host "Acorn is ready."
Write-Host "Launch Acorn.exe to open the application."
