pip install pyinstaller
pyinstaller --noconfirm --onefile --name MapMyPic --icon "app/static/app.ico" --add-data "app/static;app/static" launcher.py

$targetDir = "C:\DATA\Development\20260421_ChansPhotoFrame_byAI\Tools\MapMyPic"
New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
Copy-Item -Path "dist\MapMyPic.exe" -Destination "$targetDir\MapMyPic.exe" -Force

Write-Host "Build complete: dist\MapMyPic.exe"
Write-Host "Deployed to: $targetDir\MapMyPic.exe"
