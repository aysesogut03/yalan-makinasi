@echo off
rem Çift tıklayınca bütün sistemi açar: ESP'yi bulur (takılı değilse söyler), tarayıcıyı açar.
rem Kapatmak için bu pencerede Ctrl+C. İlk kez: python baslat.py --kur
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
set EK=
if exist "goruntu_isleme\.venv" set EK=--goruntu --kamera tarayici
%PY% baslat.py --esp-bul %EK%
pause
