import json

from sqlalchemy import select, insert
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from yxm.domain.state import DialogueState
from yxm.models.dialogue_state import DialogueStateRecord

class DialogueStateRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def load_state(self, sender_id: str) -> DialogueState:
        """
        读操作
        """

        # 1. 定义sql
        sql = select(DialogueStateRecord).where(DialogueStateRecord.sender_id == sender_id)

        # 2. 执行sql
        result = await self.session.execute(sql)

        # 3. 获取结果
        sate = result.scalar_one_or_none()

        if sate:
            # json->dict
            state_dict = json.loads(sate.state_json)
            # dict->object
            return DialogueState.model_validate(state_dict)

        return DialogueState(sender_id=sender_id)

    async def save_state(self, dialogue_state: DialogueState):
        """
        写操作(插入、修改)
        传统：插入之前先查询该条件（sender_id）对应的记录是否存在，如果不存在 则插入，反之修改
        进阶：负责将插入sql直接升级为修改sql(主键重复机制判断)
        :return:
        """

        # 1. 得到DialogueState的json字符串
        state_dict = dialogue_state.model_dump(mode="json")
        state_json: str = json.dumps(state_dict)

        # 2. 定义插入的sql语句
        # 向DialogueStateRecord中的dialogue_states表中插入数据
        # 注意这里的依赖是：sqlalchemy.dialects.mysql.insert而不是sqlalchemy.insert
        insert_sql = insert(DialogueStateRecord).values(
            sender_id=dialogue_state.sender_id, state_json=state_json
        )

        # 3. 升级update语句的sql,前边没执行成功才执行这个
        update_sql = insert_sql.on_duplicate_key_update(
            state_json=insert_sql.inserted.state_json
        )

        # 4. 执行sql
        await  self.session.execute(update_sql)

        # 5. 提交
        await self.session.commit()

