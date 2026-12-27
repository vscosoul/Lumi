@echo off
cd /d "%~dp0"
echo Zamknij Lumi przed budowaniem, potem nacisnij dowolny klawisz.
pause >nul
env\Scripts\python.exe -m pip install pyinstaller || goto fail
env\Scripts\python.exe icon.py || goto fail
env\Scripts\python.exe -m PyInstaller --noconfirm --windowed --name Lumi --icon lumi.ico --collect-all vosk --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime tray.py || goto fail
for %%F in (moj_dzwiek.wav) do if exist "%%F" copy /y "%%F" dist\Lumi\_internal\ >nul
call ZROB_INSTALATOR.bat
exit /b
:fail
echo.
echo Cos poszlo nie tak, zrob zrzut ekranu.
pause
