import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncEngine, AsyncSession
from yxm.conf.config import settings

engine:AsyncEngine | None = None
async_session:async_sessionmaker[AsyncSession] | None = None
# 初始化数据库连接资源
def init_db_engine():

    print("初始化连接资源")

    global engine,async_session

    # 先创建引擎:数据库资源管理器，管理着数据库连接池
    engine = create_async_engine(
        settings.database_url,
        echo=True,  #打印SQL
        echo_pool=True,  #打印数据库连接池日志
        pool_size=10,  #连接池中常驻连接数量
        max_overflow=10,  #连接池被占满后被扩展的链接数量
        pool_recycle=300,  #默认是-1，不会主动回收链接，=300是五分钟没人使用链接，就把连接数释放掉
        #每次从数据库连接池取出，取出链接之前，先向数据库发送一个心跳查询（SELECT 1）
        #若连接已断开则自动丢弃当前连接并创建新连接，避免发生连接失效的错误
        pool_pre_ping=True
    )
    # 再由引擎创建session
    # expire_on_commit = False，在提交数据之后，若数据库更改，仍然获取的是内存旧的数据，不是磁盘中最新的数据
    # expire_on_commit = True，在commit之后缓存中的就过期了，下次再取数据直接从磁盘中取最新的，但是异步场景不支持，只能支持False，所以在异步场景的时候必须写，否则会报错
    async_session = async_sessionmaker(engine,expire_on_commit=False)

# 关闭资源
async def close_db_engine():
    print("数据库资源关闭。。。。")

    if engine is not None:
        await engine.dispose()

if __name__ == "__main__":
    async def test():
        init_db_engine()
        # 获取session对象
        async with async_session() as session:
            result = await session.execute(text("SELECT 1"))
            data_all = result.fetchall()
            print(data_all)
            data_one = result.fetchone()
            print(data_one)
        await close_db_engine()

    asyncio.run(test())
# 再由session访问远程数据库