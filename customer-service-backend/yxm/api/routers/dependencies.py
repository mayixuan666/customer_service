from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from yxm.repository.dialogue_state_repository import DialogueStateRepository
from yxm.engine.dialogue_engine import DialogueEngine
from yxm.service.dialogue_service import DialogueService
from yxm.infrastructure import database  #如果在取的时候取得session，此时数据库可能还没被初始化出来，所以取到的是空值
from yxm.engine.builder import build_dialogue_engine
"""
1.请求从前端交给FastAPI,FastAPI作为web层调用service层
2.service层调用Repository层
3.Repository初始化时通过get_session()方法将self.session注入
4.get_session执行async_session()中的async with async_session() as session
5.从数据库池中取出一个session对象：yield session
6.yield使当前get_session()停止执行，把session对象向外提供，交给Repository使用
7.一直到此次调用中相关的Repository，Service，Web全部逻辑执行完成，返回给前端相应之后，程序回到get_session()下面继续执行
8.退出async with，session归还给数据库连接池
"""


# 创建session实例
async def get_session():
    """
    实际流程：
        进入 async with → 打开 session
        yield session → 把 session 交给repository函数使用
        路由函数执行完毕 → 回到 yield 之后
        退出 async with → 自动关闭 session ✅
    :return:
    """
    # 用的时候再从database中现取出session，这个时候数据库一定初始化好了
    async with database.async_session() as session:  # 异步方式获取session  获取session要网络传输（耗时的）
        yield session  #只有用完session才继续向下执行

# 创建Repository的实例
async def get_dialogue_state_repository(session: AsyncSession = Depends(get_session)):
    """
    创建 DialogueStateRepository 实例

    依赖链执行顺序：
       1. get_session() 打开 session 并 yield
       2. 这里拿到 session，创建 Repository
       3. Repository 被Service使用，Service被路由函数使用
       4. 路由函数返回后，get_session() 继续执行，自动关闭 session
    :param session:
    :return:
    """
    return DialogueStateRepository(session=session)
    # 3. 函数返回后，FastAPI 继续执行 get_session()

_dialogue_engine: DialogueEngine | None = None

def init_dialogue_engine():
    global _dialogue_engine
    _dialogue_engine = build_dialogue_engine()  # 构建引擎的方法
async def get_engine():
    return _dialogue_engine

async def get_dialogue_service(
        dialogue_state_repository: DialogueStateRepository = Depends(get_dialogue_state_repository),
        dialogue_engine: DialogueEngine = Depends(get_engine)
) -> DialogueService:
    return DialogueService(dialogue_state_repository=dialogue_state_repository, dialogue_engine=dialogue_engine)

