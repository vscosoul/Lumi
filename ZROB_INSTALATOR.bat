@echo off
cd /d "%~dp0"
if not exist dist\Lumi\Lumi.exe echo Najpierw uruchom ZROB_EXE.bat && pause && exit /b
call :find
if not defined ISCC winget install -e --id JRSoftware.InnoSetup --accept-package-agreements --accept-source-agreements
call :find
if not defined ISCC goto fail
"%ISCC%" lumi.iss || goto fail
start "" instalator\LumiSetup.exe
exit /b
:find
for %%V in (6 7) do for %%D in ("%ProgramFiles(x86)%" "%ProgramFiles%" "%LOCALAPPDATA%\Programs") do if exist "%%~D\Inno Setup %%V\ISCC.exe" set "ISCC=%%~D\Inno Setup %%V\ISCC.exe"
exit /b
:fail
echo Cos poszlo nie tak, zrob zrzut ekranu.
pause
