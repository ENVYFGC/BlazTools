@echo off
setlocal
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
if "%~1"=="" (
  echo Drag a PAC, HIP, HPL, CFPL or DDS file onto bbchar.bat to open it.
  echo Drag the folder it made onto bbchar.bat to pack your changes back.
  pause
  exit /b
)
:next
if "%~1"=="" goto done
%PY% "%~dp0bbchar.py" "%~1"
shift
goto next
:done
echo.
echo Done. The results are in a folder next to what you dropped.
pause
