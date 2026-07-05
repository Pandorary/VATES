@echo off
chcp 65001 >nul
echo ============================================
echo   VATES 开发环境启动脚本
echo ============================================

REM 脚本位于 scripts/ 子目录，项目根目录为上一级
set ROOT=%~dp0..

echo [1/3] 清理旧进程...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8080.*LISTENING" 2^>nul') do taskkill /f /pid %%a 2>nul
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5170.*LISTENING" 2^>nul') do taskkill /f /pid %%a 2>nul
echo.

echo [2/3] 启动后端 (端口 8080)...
start "VATES-Backend" cmd /c "cd /d %ROOT% && set PYTHONPATH=%ROOT%;%ROOT%backend && uvicorn backend.app.main:app --host 0.0.0.0 --port 8080 --reload"
echo     后端启动中，请稍候...
echo     等待后端就绪...
timeout /t 3 /nobreak >nul
curl -s -o nul -w "%%{http_code}" http://localhost:8080/api/health | findstr "200" >nul
if %errorlevel% neq 0 (
    echo     [错误] 后端健康检查失败！请检查后端是否正常启动。
    echo     可查看后端窗口输出排查问题。
) else (
    echo     后端存活验证通过。
)

echo [3/3] 启动前端 (端口 5170)...
start "VATES-Frontend" cmd /c "cd /d %ROOT%frontend && npm run dev"
echo     前端启动中，请稍候...

echo.
echo ============================================
echo   启动完成！
echo   后端: http://localhost:8080
echo   前端: http://localhost:5170
echo ============================================
pause
