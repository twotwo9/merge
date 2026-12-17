@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem build_exe(one-dir) for launcher.py: Run beside launcher.py.
rem Output goes to a SHORT folder (OUTROOT) because Windows fails on paths longer than 260 characters.
set "PYTHON_EXE="
set "APP_NAME=Launcher"
set "OUTROOT=C:\LAUNCHER_build"
set "RC=1"
cd /d "%~dp0"
if errorlevel 1 goto :badfolder
set "PY="
if defined PYTHON_EXE set PY="%PYTHON_EXE%"
if defined PY goto :checkpython
python -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto :checkpython
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY goto :nopython
:checkpython
echo [1/5] Checking Python...
%PY% -c "import sys; print(sys.executable); print(sys.version); sys.exit(0 if sys.platform=='win32' else 1)"
if errorlevel 1 goto :nopython

echo [2/5] Checking launcher.py...
if not exist "launcher.py" goto :missinglauncher
%PY% -c "import ast,sys; ast.parse(open('launcher.py',encoding='utf-8').read()); print('launcher.py syntax OK')"
if errorlevel 1 goto :syntaxfailed

echo [3/5] Checking dependencies...
%PY% -c "import PyInstaller,PIL,tkinter; print('PyInstaller',PyInstaller.__version__)"
if not errorlevel 1 goto :depsready
echo Required packages are missing. Install without upgrading existing packages?
choice /C YN /N /M "Install [Y/N]: "
if errorlevel 2 goto :depsfailed
%PY% -m pip install pyinstaller pillow
if errorlevel 1 goto :depsfailed
%PY% -c "import PyInstaller,PIL,tkinter"
if errorlevel 1 goto :depsfailed
:depsready
echo [4/5] Checking icon...
if not exist "launcher.ico" goto :noicon
%PY% -c "import sys; d=open('launcher.ico','rb').read(4); sys.exit(0 if d==b'\x00\x00\x01\x00' else 1)"
if errorlevel 1 goto :badicon
echo Using icon: %CD%\launcher.ico
:build
echo [5/5] Building one-dir package...
echo Close the old EXE first. Existing output will be replaced.
if exist "%OUTROOT%\dist\%APP_NAME%" rmdir /s /q "%OUTROOT%\dist\%APP_NAME%"
%PY% -m PyInstaller -y --onedir --noconsole --clean ^
 --name "%APP_NAME%" ^
 --distpath "%OUTROOT%\dist" --workpath "%OUTROOT%\work" --specpath "%OUTROOT%" ^
 --exclude-module jedi --exclude-module parso --exclude-module IPython --exclude-module ipykernel --exclude-module ipywidgets --exclude-module notebook ^
 --hidden-import PIL._tkinter_finder ^
 --icon "%CD%\launcher.ico" "%CD%\launcher.py"
if errorlevel 1 goto :buildfailed
if not exist "%OUTROOT%\dist\%APP_NAME%\%APP_NAME%.exe" goto :buildfailed
set "RC=0"
echo Refreshing Windows icon cache...
if exist "%windir%\System32\ie4uinit.exe" "%windir%\System32\ie4uinit.exe" -show
echo.
echo BUILD COMPLETE: "%OUTROOT%\dist\%APP_NAME%\%APP_NAME%.exe"
echo If Explorer still shows an old icon: right-click the EXE - Properties - General to check the real icon,
echo then run: ie4uinit.exe -ClearIconCache  (or copy the folder to a new place / sign out and in).
echo Copy the ENTIRE "%APP_NAME%" folder, including _internal if present.
echo launcher_settings.json and the font folder are looked up beside/above the EXE.
echo The programs (driving_log, cctv_shp_copy) are not bundled: the launcher starts them from their own folders.
goto :finish
:noicon
echo ERROR: launcher.ico not found. Put launcher.ico beside this BAT and launcher.py.
goto :finish
:badicon
echo ERROR: launcher.ico is not a valid ICO file.
goto :finish
:badfolder
echo ERROR: Cannot open project directory.
goto :finish
:nopython
echo ERROR: Working Windows Python not found. Set PYTHON_EXE at the top.
goto :finish
:missinglauncher
echo ERROR: Put this BAT beside launcher.py.
goto :finish
:syntaxfailed
echo ERROR: launcher.py has a syntax error. Read the message above.
goto :finish
:depsfailed
echo ERROR: Dependency check/install failed for the selected Python.
echo Read the package error above; Tcl/Tk may require repairing Python.
goto :finish
:buildfailed
echo ERROR: Build failed. Read the error above.
echo Warnings: %OUTROOT%\work\%APP_NAME%\warn-%APP_NAME%.txt
echo If the error says No such file or directory with a very long path, set OUTROOT at the top to a shorter folder.
:finish
echo.
pause
exit /b %RC%
