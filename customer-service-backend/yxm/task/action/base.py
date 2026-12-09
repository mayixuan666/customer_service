from abc import ABC, abstractmethod
from typing import List, Dict, Any

from pydantic import BaseModel
from yxm.domain.messages import BotMessage
from yxm.domain.state import DialogueState

class ActionResult(BaseModel):
    # action返回值
    messages:List[BotMessage] = []
    slot_updates:dict[str,Any] = {}

class Action(ABC):
    # action的抽象基类
    name:str

    @abstractmethod
    async def run(self,state:DialogueState,action_kwargs:dict[str,Any]) -> ActionResult:
        pass
