from typing import List

from yxm.task.flow.flows import FlowsList
from yxm.domain.messages import BotMessage
from yxm.task.command.models import Command
from yxm.domain.state import DialogueState
from yxm.task.command.processor import CommandProcessor
from yxm.task.action.runner import ActionRunner
from yxm.task.flow.executor import FlowExecutor

class TaskHandler:

    def __init__(self, flows: FlowsList,command_processor:CommandProcessor,action_runner:ActionRunner,flow_executor:FlowExecutor):
        self.flows = flows
        self.command_processor = command_processor
        self.flow_executor = flow_executor
        self.action_runner = action_runner

    async def handle(self,commands:list[Command],state:DialogueState) -> List[BotMessage]:
        # 推进流程执行commands

        # 1.修改state状态信息（CommandProcessor）
        self.command_processor.run(commands,state,self.flows)


        # 推进流程，生成客服回复（FlowExecutor（执行）、Action（定义动作））
        messages:List[BotMessage] = await self.flow_executor.run_task(state,self.flows,self.action_runner)

        return messages

