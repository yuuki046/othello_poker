@echo off
rem Run start.bat first. Then send the https://....trycloudflare.com address to your friends.
where cloudflared >nul 2>nul || (
  echo cloudflared was not found. See README.md
  pause
  exit /b
)
cloudflared tunnel --url http://127.0.0.1:8000
pause
