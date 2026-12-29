@echo off
rem ======================================================================
rem  sign-EXAMPLE.bat  -  how BUILD.bat signs Apex.exe
rem
rem  1. Buy an OV code-signing certificate in the name of
rem     VijethaArc Synergies Private Limited (any code-signing seller, such as DigiCert or Sectigo).
rem  2. Install the Windows SDK "Signing Tools" (gives signtool.exe) and the
rem     certificate's USB token driver, or the CA's cloud-signing tool.
rem  3. Copy this file, name the copy  sign.bat  (same folder as BUILD.bat),
rem     and fill in the lines below. BUILD.bat then signs every build.
rem  Keep sign.bat private - never put a password or PIN in a shared folder.
rem ======================================================================
set "SIGNTOOL=C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\signtool.exe"
rem Certificate on a USB token / in the Windows certificate store: pick it by its subject name
"%SIGNTOOL%" sign /n "VijethaArc Synergies Private Limited" /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /d "Apex" "%~1"
if errorlevel 1 exit /b 1
"%SIGNTOOL%" verify /pa "%~1"
if errorlevel 1 exit /b 1
exit /b 0
