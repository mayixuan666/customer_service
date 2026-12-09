#!/usr/bin/env python3
"""
电商业务服务启动脚本
"""
from __future__ import annotations

import sys

import uvicorn

from app.config import settings

# Windows 控制台默认 GBK，无法输出 emoji，这里强制使用 UTF-8
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def main():
    """启动 FastAPI 应用"""
    print(f"🚀 正在启动 yxm 电商业务服务...")
    print(f"📍 API 地址: http://{settings.app_host}:{settings.app_port}")
    print(f"📚 API 文档: http://{settings.app_host}:{settings.app_port}/docs")
    
    uvicorn.run(
        "app.app:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=True,  # 开发模式自动重载
        log_level="info"
    )


if __name__ == "__main__":
    main()
