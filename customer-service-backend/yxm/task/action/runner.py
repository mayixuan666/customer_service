from typing import Any

from pydantic import BaseModel
from yxm.task.action.registry import ActionRegistry
from yxm.domain.state import DialogueState
from yxm.task.action.base import ActionResult

class ActionCall(BaseModel):
    """定义调用的action的关键要素"""
    action_name:str
    action_kwargs:dict[str,Any] = {}

class ActionRunner:
    """通过给定的action-call调用action"""
    def __init__(self,registry:ActionRegistry):
        self.registry = registry

    async def run(self,action_call:ActionCall,state:DialogueState) -> ActionResult:
        # 1.根据action的名字从注册表中获取action
        action_name = action_call.action_name
        action = self.registry.get(action_name)

        # 调用action获取结果
        return await action.run(state,action_call.action_kwargs)