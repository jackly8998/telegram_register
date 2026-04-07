@echo off
setlocal

rem Daemon manager script (Windows)
rem Usage:
rem   start_daemon.bat start invite
rem   start_daemon.bat stop all
rem   start_daemon.bat status
rem   start_daemon.bat logs invite 100

set "PROJECT_DIR=%~dp0"
cd /d "%PROJECT_DIR%"

set "PYTHON_CMD="
where py >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON_CMD=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PYTHON_CMD=python"
    )
)

if "%PYTHON_CMD%"=="" (
    echo [ERROR] Python not found in PATH
    exit /b 1
)

set "ACTION=%~1"
set "DAEMON_NAME=%~2"
set "PARAM3=%~3"

if "%ACTION%"=="" goto :help
if /i "%ACTION%"=="help" goto :help
if /i "%ACTION%"=="-h" goto :help
if /i "%ACTION%"=="--help" goto :help

if /i "%ACTION%"=="status" (
    call %PYTHON_CMD% daemon_manager.py status
    exit /b %errorlevel%
)

if /i "%ACTION%"=="install" (
    if not exist "requirements.txt" (
        echo [ERROR] requirements.txt not found
        exit /b 1
    )
    call %PYTHON_CMD% -m pip install -r requirements.txt
    exit /b %errorlevel%
)

if /i "%ACTION%"=="quick" (
    call %PYTHON_CMD% daemon_manager.py start all
    if not %errorlevel%==0 exit /b %errorlevel%
    call %PYTHON_CMD% daemon_manager.py status
    exit /b %errorlevel%
)

if "%DAEMON_NAME%"=="" (
    echo [ERROR] Missing daemon name: invite/listener/all
    goto :help
)

if /i "%ACTION%"=="start" (
    call %PYTHON_CMD% daemon_manager.py start "%DAEMON_NAME%"
    exit /b %errorlevel%
)

if /i "%ACTION%"=="stop" (
    call %PYTHON_CMD% daemon_manager.py stop "%DAEMON_NAME%"
    exit /b %errorlevel%
)

if /i "%ACTION%"=="restart" (
    call %PYTHON_CMD% daemon_manager.py restart "%DAEMON_NAME%"
    exit /b %errorlevel%
)

if /i "%ACTION%"=="logs" (
    if "%PARAM3%"=="" set "PARAM3=50"
    call %PYTHON_CMD% daemon_manager.py logs "%DAEMON_NAME%" --lines "%PARAM3%"
    exit /b %errorlevel%
)

echo [ERROR] Unknown action: %ACTION%

:help
echo.
echo Daemon manager script (Windows)
echo.
echo Usage: start_daemon.bat [action] [daemon]
echo.
echo Actions:
echo   start     Start daemon
echo   stop      Stop daemon
echo   restart   Restart daemon
echo   status    Show daemon status
echo   logs      Show daemon logs
echo   install   Install dependencies
echo   quick     Start all daemons quickly
echo   help      Show help
echo.
echo Daemons:
echo   invite    Invite daemon
echo   listener  Listener daemon
echo   all       All daemons
echo.
exit /b 1
