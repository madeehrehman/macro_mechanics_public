@echo off
REM Batch script to run PPO training with log redirection
REM This prevents terminal memory issues by writing logs to file

set LOGDIR=logs\ppo\training
set LOGFILE=%LOGDIR%\training_%date:~-4%%date:~-7,2%%date:~-10,2%_%time:~0,2%%time:~3,2%%time:~6,2%.log

REM Replace spaces and colons in log filename
set LOGFILE=%LOGFILE: =0%
set LOGFILE=%LOGFILE::=%

REM Create log directory
if not exist "%LOGDIR%" mkdir "%LOGDIR%"

echo Starting PPO training...
echo Logs will be written to: %LOGFILE%
echo Press Ctrl+C to stop (logs will be preserved)
echo.

REM Run training with output redirection
python train_sac_agent.py > "%LOGFILE%" 2>&1

echo.
echo Training completed. Check logs at: %LOGFILE%
pause

