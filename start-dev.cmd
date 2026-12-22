@echo off
setlocal
cd /d "%~dp0"
if /i "%~1"=="--backend" goto backend
if /i "%~1"=="--frontend" goto frontend
if /i "%~1"=="--events" goto events
if /i "%~1"=="--jobs" goto jobs
if not "%~1"=="" if /i not "%~1"=="--check" if /i not "%~1"=="--setup" (
    echo Usage: start-dev.cmd [--check ^| --setup]
    exit /b 1
)
set "ERP_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if exist "%ERP_PYTHON%" goto dependencies
if /i "%~1"=="--check" (
    echo [ERROR] Project virtual environment is missing. Run start-dev.cmd --setup.
    goto failed
)
python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
if not errorlevel 1 (
    echo [SETUP] Creating backend\.venv...
    python -m venv "%~dp0backend\.venv"
    if errorlevel 1 goto failed
    goto dependencies
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Install Python 3.12 or newer with venv and pip support.
    goto failed
)
echo [SETUP] Creating backend\.venv...
py -3 -m venv "%~dp0backend\.venv"
if errorlevel 1 goto failed

:dependencies
if /i "%~1"=="--check" goto check_dependencies
"%ERP_PYTHON%" "%~dp0scripts\setup_dev.py"
if errorlevel 1 goto failed
if /i "%~1"=="--setup" exit /b 0
goto configuration

:check_dependencies
"%ERP_PYTHON%" "%~dp0scripts\setup_dev.py" --check
if errorlevel 1 goto failed

:configuration
if not exist "backend\.env" (
    echo [ERROR] Copy backend\.env.example to backend\.env and configure MySQL.
    echo Then run backend\.venv\Scripts\python.exe backend\manage.py migrate.
    goto failed
)
"%ERP_PYTHON%" backend\manage.py check --database default
if errorlevel 1 goto failed
"%ERP_PYTHON%" backend\manage.py migrate --check
if errorlevel 1 (
    echo [ERROR] Database unavailable or migrations pending. Check MySQL and run manage.py migrate.
    goto failed
)
"%ERP_PYTHON%" backend\manage.py pluginctl --source-only
if errorlevel 1 goto failed
if /i "%~1"=="--check" (
    "%ERP_PYTHON%" backend\manage.py init_admin --check
    if errorlevel 1 goto failed
    echo [OK] Dependencies, configuration and MySQL migration status checked.
    exit /b 0
)
"%ERP_PYTHON%" backend\manage.py init_admin
if errorlevel 1 goto failed
"%ERP_PYTHON%" "%~dp0scripts\run_dev.py"
exit /b %errorlevel%

:backend
cd /d "%~dp0backend"
"%~dp0backend\.venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8001
exit /b %errorlevel%

:frontend
cd /d "%~dp0frontend"
call npm.cmd run dev -- --port 5174 --strictPort --open
exit /b %errorlevel%

:events
cd /d "%~dp0backend"
"%~dp0backend\.venv\Scripts\python.exe" manage.py process_events --watch
exit /b %errorlevel%

:jobs
cd /d "%~dp0backend"
"%~dp0backend\.venv\Scripts\python.exe" manage.py job_worker --watch
exit /b %errorlevel%

:failed
echo [ERROR] Setup or checks failed. Services were not started.
if "%~1"=="" pause
exit /b 1
