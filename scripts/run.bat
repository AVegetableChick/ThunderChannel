@echo off
setlocal
cd /d "%~dp0.."

if exist "F:\Anaconda3\envs\thunderchannel\python.exe" (
    "F:\Anaconda3\envs\thunderchannel\python.exe" main.py %*
) else (
    conda run -n thunderchannel python main.py %*
)
