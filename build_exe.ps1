pip install pyinstaller
pyinstaller --noconfirm --onefile --name MapMyPic --icon "app/static/app.ico" --add-data "app/static;app/static" launcher.py
Write-Host "Build complete: dist\MapMyPic.exe"
