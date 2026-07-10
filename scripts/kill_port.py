"""杀掉占用指定端口的进程 — 只杀固定端口，不误伤其他服务"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import settings

PORTS = {
    "backend": settings.BACKEND_PORT,
    "frontend": settings.FRONTEND_PORT,
}


def kill_port(port: int) -> list[str]:
    """杀掉占用指定端口的进程，返回杀掉的 PID 列表"""
    killed = []
    try:
        result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True, text=True, shell=True,
        )
        pids = set()
        for line in result.stdout.splitlines():
            if f":{port}" in line and "LISTENING" in line:
                parts = line.strip().split()
                pid = parts[-1]
                if pid.isdigit():
                    pids.add(pid)

        if not pids:
            print(f"  [OK] 端口 {port} 未被占用")
            return killed

        print(f"  [INFO] 端口 {port} 被 PID {', '.join(pids)} 占用，正在终止...")
        for pid in pids:
            r = subprocess.run(
                ["taskkill", "/f", "/pid", pid],
                capture_output=True, text=True, shell=True,
            )
            if r.returncode != 0:
                print(f"  [WARN] 杀掉 PID {pid} 失败: {r.stderr.strip()}")
            else:
                print(f"  [OK] 已杀掉 PID {pid}")
                killed.append(pid)
    except Exception as e:
        print(f"  [ERROR] kill_port({port}): {e}")
    return killed


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="杀掉占用固定端口的进程")
    parser.add_argument(
        "target",
        nargs="*",
        choices=["backend", "frontend", "all"],
        default=["all"],
        help="要清理的服务 (默认: all)",
    )
    args = parser.parse_args()

    targets = args.target if args.target else ["all"]

    for name, port in PORTS.items():
        if "all" in targets or name in targets:
            kill_port(port)
