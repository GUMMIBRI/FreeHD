@echo off
setlocal
cd /d "%~dp0"
if not exist build mkdir build
cl /nologo /TC /O2 /MT /LD /std:c17 probe.c /Fobuild\probe.obj /Febuild\probe.dll /link /IMPLIB:build\probe.lib
exit /b %errorlevel%
