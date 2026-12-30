@echo off
setlocal EnableExtensions
title Apex - Run practice
cd /d "%~dp0"
set "ROOT=%~dp0"
rem The quickest way to look at a new version: opens it from the source, with made-up records, without building anything.
rem It works as the TEST copy, so real records are never opened.
set "APEX_EDITION=test"
set "UNT_EDITION=test"
if not exist "%ROOT%app\apex_window.py" goto :incomplete

rem ---- find Python 3.13 or newer (the Microsoft Store "python" alias is not one) --
rem  Apex needs 3.13, because the private link between the PCs uses a part that came with it.
set "PY="
for %%V in (3.13 3.14) do (
  if not defined PY py -%%V -c "import ssl; assert hasattr(ssl.SSLContext, 'set_psk_client_callback')" >nul 2>&1 && set "PY=py -%%V"
)
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not defined PY python -c "import ssl; assert hasattr(ssl.SSLContext, 'set_psk_client_callback')" >nul 2>&1 && set "PY=python"
if not defined PY goto :nopython
echo Using:
%PY% -c "import sys; print('Python', sys.version.split()[0])"
echo.
rem the libraries are kept for the next version too, so only the first run is slow
set "VENV=%LOCALAPPDATA%\VijethaArc\ApexBuild\venv"
set "VPY=%VENV%\Scripts\python.exe"
rem an environment that is broken, or made with an older Python, is made again
if exist "%VPY%" "%VPY%" -c "import ssl, pip; assert hasattr(ssl.SSLContext, 'set_psk_client_callback')" >nul 2>&1 && goto :haveenv
if exist "%VENV%" rmdir /s /q "%VENV%" >nul 2>&1
echo Creating the build environment...
%PY% -m venv "%VENV%"
if errorlevel 1 goto :fail
:haveenv
if not exist "%VPY%" goto :fail
rem when every library is there already, nothing is asked of the internet
"%VPY%" "%ROOT%app\tools\have_libraries.py" "%ROOT%app\requirements-window.txt" >nul 2>&1 && goto :havelibs
echo Installing libraries - needs internet the first time...
"%VPY%" -m pip install --disable-pip-version-check -q -r "%ROOT%app\requirements-window.txt"
if errorlevel 1 goto :fail
:havelibs

echo.
echo Opening Apex with made-up records. Username: owner   Password: practice makes perfect
echo Leave this window open while you use it.
"%VPY%" "%ROOT%app\apex_window.py" --practice
if errorlevel 1 goto :fail
exit /b 0

:incomplete
echo.
echo This folder is incomplete. Unzip the full source zip again and run this file from it.
pause
exit /b 1
:nopython
echo.
echo Python 3.13 was not found on this PC. Apex needs it. Python 3.12, which Compass uses, can stay beside it.
echo.
choice /c YN /m "Install Python 3.13 from Microsoft's winget now"
if errorlevel 2 goto :byhand
winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
  echo.
  echo It could not be installed that way. Do it by hand:
  goto :byhand
)
echo.
echo Python 3.13 is installed. Close this window and double-click this file again.
pause
exit /b 1
:byhand
echo  1. Download Python 3.13 from https://www.python.org/downloads/windows/
echo  2. Run the installer and TICK "Add python.exe to PATH" on the first screen.
echo  3. Close this window and double-click this file again.
pause
exit /b 1

:fail
echo.
echo *** Apex did not open - send me a photo or a copy of what it says above. ***
pause
exit /b 1
