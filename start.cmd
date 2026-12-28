@echo off
setlocal
cd /d "%~dp0"
where.exe python >nul 2>nul
if not errorlevel 1 (
  set "PYTHON_CMD=python"
) else (
  where.exe py >nul 2>nul
  if errorlevel 1 (
    echo Python 3.10 or later is required. No installer was run.
    pause
    exit /b 2
  )
  set "PYTHON_CMD=py -3"
)
if /i "%~1"=="--check" (
  %PYTHON_CMD% -B -m unittest discover -s tests
  if errorlevel 1 exit /b 1
  exit /b 0
)
echo Patchmas - offline replay. No account or API key is needed.
echo Stop with Ctrl+C or close this window.
%PYTHON_CMD% -B -m patchmas --open --port 0
if errorlevel 1 (
  echo Launch failed. Check Python 3.10+ and folder permissions.
  pause
  exit /b 1
)
