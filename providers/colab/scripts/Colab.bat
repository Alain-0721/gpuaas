@echo off
chcp 65001 >nul
python "%~dp0sync_colab_url.py" %*
echo.
pause
