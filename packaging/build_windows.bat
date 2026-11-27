@echo off
rem ============================================================================
rem  Builds on Windows:   dist\SmartOrganizer-Setup.exe           (installer)
rem                       dist\SmartOrganizer-Portable-Setup.exe  (portable extractor)
rem                       dist\SmartOrganizer-Portable.zip        (portable zip)
rem  Needs: Python 3.12 (python.org) and Inno Setup 6.3+ (https://jrsoftware.org/isdl.php).
rem  Run from anywhere:  packaging\build_windows.bat
rem ============================================================================
setlocal
cd /d "%~dp0\.."
python -m venv .venv-build || goto :err
call .venv-build\Scripts\activate.bat || goto :err
python -m pip install --upgrade pip pyinstaller pillow mutagen pypdf || goto :err
python packaging\make_icons.py || goto :err
pyinstaller --noconfirm --clean --distpath dist --workpath build packaging\smart_organizer.spec || goto :err

rem --- prove the frozen app works before packaging it (uses a throw-away data folder)
set "SMART_ORGANIZER_HOME=%TEMP%\so-selfcheck"
start "" /wait dist\SmartOrganizer\SmartOrganizer.exe --self-check
if errorlevel 1 ( echo SELF-CHECK FAILED - see %SMART_ORGANIZER_HOME%\selfcheck.json & goto :err )
set "SMART_ORGANIZER_HOME="

rem --- portable folder (= same app + a portable.flag file) and zip
if exist dist\SmartOrganizer-Portable rmdir /s /q dist\SmartOrganizer-Portable
xcopy /E /I /Y /Q dist\SmartOrganizer dist\SmartOrganizer-Portable >nul || goto :err
echo portable> dist\SmartOrganizer-Portable\portable.flag
copy /Y packaging\portable_README.txt dist\SmartOrganizer-Portable\README.txt >nul
if exist dist\SmartOrganizer-Portable.zip del dist\SmartOrganizer-Portable.zip
powershell -NoProfile -Command "Compress-Archive -Path 'dist\SmartOrganizer-Portable\*' -DestinationPath 'dist\SmartOrganizer-Portable.zip'" || goto :err

rem --- installers
for /f %%v in ('python -c "import smart_organizer_v2 as s;print(s.__version__)"') do set VERSION=%%v
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" ( echo Inno Setup 6 not found - install it from https://jrsoftware.org/isdl.php and run again & goto :err )
"%ISCC%" /DAppVersion=%VERSION% packaging\installer.iss || goto :err
"%ISCC%" /DAppVersion=%VERSION% /DPORTABLE packaging\installer.iss || goto :err
echo.
echo DONE - see the dist folder.
exit /b 0
:err
echo BUILD FAILED
exit /b 1
