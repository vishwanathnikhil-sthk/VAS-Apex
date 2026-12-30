@echo off
setlocal EnableExtensions
title Apex - Build
cd /d "%~dp0"
set "ROOT=%~dp0"
rem  "BUILD.bat test" (or BUILD-TEST.bat) makes the TEST build: own records, PDFs marked TEST BUILD
set "NAME=Apex"
set "KIND="
if /i "%~1"=="test" set "NAME=Apex TEST"
if /i "%~1"=="test" set "KIND=--test"
rem the edition comes from this file alone, not from what an earlier window left behind
set "APEX_EDITION="
set "UNT_EDITION="
if defined KIND set "APEX_EDITION=test"
set "OUT=%ROOT%%NAME%"
set "ZIPFILE=%ROOT%%NAME%.zip"
set "TMPB=%ROOT%_build"

echo ==============================================================
echo   %NAME% - build the program
echo.
echo   Result (next to this file):
echo     %NAME%\%NAME%.exe   - the program (keep the _internal folder next to it)
echo     %NAME%.zip          - same, zipped
if defined KIND echo   TEST build: keeps its records in Documents\Apex TEST Data
echo ==============================================================
echo.

rem ---- pre-flight: every input the build needs ---------------------
for %%F in ("app\apex_window.py" "app\requirements-window.txt" "app\tools\build_windows.py" "app\README.txt") do (
  if not exist "%ROOT%%%~F" ( echo Missing file: %%~F & goto :incomplete )
)
for %%D in ("app\apex" "app\apexwin" "app\trade\api" "app\trade\core" "app\trade\ui" "app\trade\fonts") do (
  if not exist "%ROOT%%%~D\" ( echo Missing folder: %%~D & goto :incomplete )
)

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

rem ---- private build environment, kept in the hidden _build folder ----
if not exist "%TMPB%" mkdir "%TMPB%"
attrib +h "%TMPB%" >nul 2>&1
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
echo Building %NAME%.exe and testing it - takes 2-4 minutes...
"%VPY%" "%ROOT%app\tools\build_windows.py" %KIND% --work "%TMPB%\work"
if errorlevel 1 goto :fail
if not exist "%TMPB%\work\out\%NAME%\%NAME%.exe" goto :fail

rem ---- optional: sign the exe. Only runs when a sign.bat sits next to this file - see sign-EXAMPLE.bat
if exist "%ROOT%sign.bat" (
  echo Signing %NAME%.exe ...
  call "%ROOT%sign.bat" "%TMPB%\work\out\%NAME%\%NAME%.exe"
  if errorlevel 1 (
    echo   Signing FAILED - check the certificate or token. Nothing was put in place.
    goto :fail
  )
) else (
  echo No sign.bat found - the program is not signed, Windows will show "Unknown Publisher".
)

rem ---- the ONE folder to share ------------------------------
rem  The old program is first moved aside whole. If it is open, that fails and nothing of it is touched.
set "OLD=%ROOT%%NAME% old"
if exist "%OLD%" rmdir /s /q "%OLD%" >nul 2>&1
if exist "%OLD%" goto :locked
if exist "%OUT%" ren "%OUT%" "%NAME% old" >nul 2>&1
if exist "%OUT%" goto :locked
xcopy "%TMPB%\work\out\%NAME%" "%OUT%\" /e /i /q /y
if errorlevel 1 goto :putback
if not exist "%OUT%\%NAME%.exe" goto :putback
if exist "%OLD%" rmdir /s /q "%OLD%" >nul 2>&1
rmdir /s /q "%TMPB%\work" >nul 2>&1
if exist "%ZIPFILE%" del /q "%ZIPFILE%"
if exist "%ZIPFILE%" goto :ziplocked
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath $env:OUT -DestinationPath $env:ZIPFILE -Force"
if errorlevel 1 goto :zipfail

echo.
echo ==============================================================
echo   DONE.  Open:        %OUT%\%NAME%.exe
echo          For other PCs, copy this zip:  %ZIPFILE%
echo   Keep "%NAME%.exe" and the "_internal" folder together.
echo ==============================================================
explorer "%OUT%"
pause
exit /b 0

:incomplete
echo.
echo This folder is incomplete. Unzip the full source zip again and run this file from it.
pause
exit /b 1

:locked
echo.
echo The old "%NAME%" folder is in use, so it was left as it was. Nothing was changed.
echo Double-click "Close Apex On This PC" in that folder, close any window showing it, then run this again.
pause
exit /b 1

:putback
echo.
echo *** The new program could not be copied - is the disk full? The old one is put back. ***
if exist "%OUT%" rmdir /s /q "%OUT%" >nul 2>&1
if exist "%OLD%" ren "%OLD%" "%NAME%" >nul 2>&1
goto :fail

:ziplocked
echo.
echo "%ZIPFILE%" is open in another program. The program folder is ready: %OUT%
pause
exit /b 1

:zipfail
echo.
echo *** The zip could not be made - scroll up to see the error. ***
echo The program folder is ready and usable: %OUT%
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
echo *** BUILD FAILED - scroll up to see the error, and send me a photo or a copy of it. ***
echo Common fixes: check the internet connection, then run this file again.
echo.
pause
exit /b 1
