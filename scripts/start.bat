@echo off
chcp 65001 >nul 2>&1
echo ============================================
echo   VATES 开发环境启动脚本
echo ============================================

REM 脚本位于 scripts/ 子目录，项目根目录为上一级
set ROOT=%~dp0..

REM ===== 固定端口（必须与 config/config.py 保持一致）=====
set BACKEND_PORT=8080
set FRONTEND_PORT=5170

echo [1/3] 清理旧进程（仅清理固定端口 %BACKEND_PORT%/%FRONTEND_PORT%）...
cd /d "%ROOT%"
python scripts/kill_port.py all
echo.

echo [2/3] 启动后端 (端口 %BACKEND_PORT%)...
start "VATES-Backend" cmd /c "cd /d %ROOT% && set PYTHONPATH=%ROOT%;%ROOT%backend && uvicorn backend.app.main:app --host 0.0.0.0 --port %BACKEND_PORT% --reload"
echo     后端启动中，请稍候...
echo     等待后端就绪...
timeout /t 3 /nobreak >nul
curl -s -o nul -w "%%{http_code}" http://localhost:%BACKEND_PORT%/api/health | findstr "200" >nul
if %errorlevel% neq 0 (
    echo     [错误] 后端健康检查失败！请检查后端是否正常启动。
    echo     可查看后端窗口输出排查问题。
) else (
    echo     后端存活验证通过。
)

echo [3/3] 启动前端 (端口 %FRONTEND_PORT%)...
start "VATES-Frontend" cmd /c "cd /d %ROOT%frontend && npm run dev"
echo     前端启动中，请稍候...

echo.
echo ============================================
echo   启动完成！
echo   后端: http://localhost:%BACKEND_PORT%
echo   前端: http://localhost:%FRONTEND_PORT%
echo ============================================
pause
