@echo off
REM Build local: cria dist\YTDownloader\YTDownloader.exe e, se o Inno Setup 6
REM estiver instalado, o instalador em release\
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller || goto :err
python -m PyInstaller --noconfirm --clean --windowed --onedir --name YTDownloader --icon assets\icon.ico --add-data "assets\icon.ico;assets" --add-data "assets\icon.png;assets" ytdownloader.py || goto :err

set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
  for /f %%v in ('python -c "import ytdownloader as y; print(y.VERSION)"') do set VER=%%v
  %ISCC% /DMyAppVersion=%VER% installer\YTDownloader.iss || goto :err
  echo Instalador criado em release\
) else (
  echo Inno Setup 6 nao encontrado - so foi criada a pasta dist\YTDownloader
)
pause
exit /b 0
:err
echo ERRO no build.
pause
exit /b 1
