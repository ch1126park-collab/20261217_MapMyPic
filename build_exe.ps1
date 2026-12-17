pip install pyinstaller
pyinstaller --noconfirm --onefile --name MapMyPic --add-data "app/static;app/static" launcher.py
Write-Host "Build complete: dist\MapMyPic.exe"
