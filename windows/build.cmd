@echo off
setlocal
pushd "%~dp0.." || exit /b 1
if not exist "bbchar.py" goto missing
for %%G in (cse cpe cf) do if not exist "db\%%G_commanddb.json" goto missing
python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo Install the build dependency with python -m pip install PyInstaller==6.12.0
    goto fail
)
python -c "import PIL" >nul 2>&1
if errorlevel 1 (
    echo Install Pillow with python -m pip install Pillow==11.3.0
    goto fail
)
python -B bbversion.py
if errorlevel 1 goto fail
set "SHEETS="
if exist "preview-templates\00.bmp" set "SHEETS=--add-data ../preview-templates:preview-templates"
if exist "preview-templates\00.png" set "SHEETS=--add-data ../preview-templates:preview-templates"
if exist "preview-templates\palmod\00.dat" set "SHEETS=--add-data ../preview-templates:preview-templates"
python -m PyInstaller %SHEETS% --noconfirm --onefile --windowed --noupx --exclude-module numpy --exclude-module matplotlib --name BlazTools --version-file "%CD%\build\version.txt" --paths "." --specpath "build" --add-data "../db/*_commanddb.json:db" --add-data "../windows/BlazTools.ico:." --icon "../windows/BlazTools.ico" "windows\launcher.py"
if errorlevel 1 goto fail
echo Built "%CD%\dist\BlazTools.exe"
popd
exit /b 0
:missing
echo Keep the windows folder next to bbchar.py and db.
:fail
popd
exit /b 1
