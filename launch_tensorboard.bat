@echo off
REM Launch TensorBoard for PPO Crisis-Aware Training
REM 
REM Usage: launch_tensorboard.bat
REM Or: launch_tensorboard.bat 6007

set PORT=%1
if "%PORT%"=="" set PORT=6006

set LOGDIR=logs/ppo_crisis_aware/tensorboard

echo ======================================================================
echo LAUNCHING TENSORBOARD
echo ======================================================================
echo.
echo Log directory: %LOGDIR%
echo Port: %PORT%
echo.
echo TensorBoard will open in your default browser at:
echo   http://localhost:%PORT%
echo.
echo Press Ctrl+C to stop TensorBoard
echo.

REM Check if log directory exists
if not exist "%LOGDIR%" (
    echo WARNING: Log directory not found: %LOGDIR%
    echo Make sure training has been run at least once.
    echo.
)

REM Launch TensorBoard
tensorboard --logdir=%LOGDIR% --port=%PORT%

