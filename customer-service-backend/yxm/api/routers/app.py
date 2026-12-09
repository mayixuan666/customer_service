from contextlib import asynccontextmanager

from fastapi import FastAPI
from yxm.api.routers.chat_router import router
from yxm.infrastructure.database import init_db_engine,close_db_engine
from yxm.infrastructure.http_client import init_http_client,close_http_client
from yxm.api.routers.dependencies import init_dialogue_engine
"""
1.启动服务：uvicorn
2.执行数据库资源的初始化（引擎，数据库连接池，session工厂对象）
3.遇到yield：暂停当前的lifespan函数执行，交出执行权给FastAPI，原地等待
4.此时FastAPI正式启动，开始监听18082端口，接收用户发送的API请求
5.关闭服务器时，FastAPI收到服务器关闭信号，通知lifespan继续执行
6.程序从暂停的yield恢复
7.执行close_db_engine()清理数据课资源，服务停止
"""

# FastAPI生命周期管理器
@asynccontextmanager
async def lifespan(app:FastAPI):
    print("服务启动")
    # app.state:全局状态
    app.state.abc = "abc"

    # 初始化连接资源
    # engine = init_db_engine()
    init_db_engine()   #async_session已经初始化
    # app.state.engine = engine
    init_http_client()

    init_dialogue_engine()
    yield  #开始接受fastAPI请求，每次启服务器的时候停一次，服务器结束之后停

    await close_http_client()
    await close_db_engine()
    print("服务停止...")

app = FastAPI(description="电商小二",lifespan=lifespan)
app.include_router(router)