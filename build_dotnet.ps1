$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) {
    throw "csc.exe not found at $csc"
}

New-Item -ItemType Directory -Force -Path "dist" | Out-Null

& $csc /nologo /target:winexe /optimize+ `
    /out:"dist\MapMyPic.exe" `
    /win32icon:"app\static\app.ico" `
    /resource:"app\static\index.html,index.html" `
    /resource:"app\static\app.ico,app.ico" `
    /r:"System.Drawing.dll" `
    /r:"System.Web.Extensions.dll" `
    /r:"System.Windows.Forms.dll" `
    "dotnet_app\ExifService.cs" `
    "dotnet_app\Estimator.cs" `
    "dotnet_app\Program.cs"

if ($LASTEXITCODE -ne 0) {
    throw "C# compilation failed with exit code $LASTEXITCODE"
}

$targetDir = "C:\DATA\Development\20260421_ChansPhotoFrame_byAI\Tools\MapMyPic"
New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
Copy-Item -Path "dist\MapMyPic.exe" -Destination "$targetDir\MapMyPic.exe" -Force

$sizeKb = [math]::Round((Get-Item "dist\MapMyPic.exe").Length / 1KB, 1)
Write-Host "Build complete: dist\MapMyPic.exe ($sizeKb KB)"
Write-Host "Deployed to: $targetDir\MapMyPic.exe"
