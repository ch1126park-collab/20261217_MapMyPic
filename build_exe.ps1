pip install pyinstaller
pyinstaller --noconfirm --onefile --name MapMyPic --icon "app/static/app.ico" --add-data "app/static;app/static" --exclude-module numpy --exclude-module setuptools --exclude-module wheel --exclude-module tkinter --exclude-module unittest launcher.py

$targetDir = "C:\DATA\Development\20260421_ChansPhotoFrame_byAI\Tools\MapMyPic"
New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
Copy-Item -Path "dist\MapMyPic.exe" -Destination "$targetDir\MapMyPic.exe" -Force

Write-Host "Build complete: dist\MapMyPic.exe"
Write-Host "Size: $([math]::Round((Get-Item 'dist\MapMyPic.exe').Length / 1MB, 2)) MB"
Write-Host "Deployed to: $targetDir\MapMyPic.exe"
