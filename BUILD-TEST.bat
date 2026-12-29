@echo off
rem Builds "Apex TEST.exe": a separate test copy of the program.
rem It keeps its own records in  C:\Users\<you>\Documents\Apex TEST Data  and marks every PDF TEST BUILD,
rem so testing never touches the real records. It can be open at the same time as the real Apex.
call "%~dp0BUILD.bat" test
