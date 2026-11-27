@echo off
rem Smart Organizer launcher: double-click. Opens in your browser. Nothing runs until you choose options.
rem If Python is missing it offers to install it (official, via winget).
setlocal
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  echo Python is not installed on this PC.
  choice /m "Install Python now with winget (official, free)"
  if errorlevel 2 goto :eof
  winget install -e --id Python.Python.3.12
  echo.
  echo Python installed. Close this window and double-click again.
  pause
  goto :eof
)
where pythonw >nul 2>nul && (start "" pythonw "%~dp0smart_organizer_v2.py") || (%PY% "%~dp0smart_organizer_v2.py")
