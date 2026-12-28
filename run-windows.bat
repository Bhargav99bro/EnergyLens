@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -m energylens.server --open
goto done
:python
python -m energylens.server --open
:done
if errorlevel 1 (
  echo Unable to start EnergyLens. Install Python 3.10 or newer and check that port 8767 is free.
  pause
)
