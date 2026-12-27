@echo off
cd /d "%~dp0"
taskkill /f /im Lumi.exe >nul 2>&1
env\Scripts\python.exe icon.py || goto fail
env\Scripts\python.exe -m PyInstaller --noconfirm --windowed --name Lumi --icon lumi.ico --collect-all vosk --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime tray.py || goto fail
if exist moj_dzwiek.wav copy /y moj_dzwiek.wav dist\Lumi\_internal\ >nul
for %%V in (6 7) do for %%D in ("%ProgramFiles(x86)%" "%ProgramFiles%" "%LOCALAPPDATA%\Programs") do if exist "%%~D\Inno Setup %%V\ISCC.exe" set "ISCC=%%~D\Inno Setup %%V\ISCC.exe"
if not defined ISCC goto fail
"%ISCC%" lumi.iss || goto fail
start "" /wait instalator\LumiSetup.exe /SILENT
start "" "%PUBLIC%\Desktop\Lumi.lnk"
exit /b
:fail
echo.
echo Cos poszlo nie tak, zrob zrzut ekranu.
pause
