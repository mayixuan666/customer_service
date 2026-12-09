import time

from yxm.domain.state import DialogueState
from yxm.domain.messages import UserMessage, ProcessResult, BotMessage, MessageType
from yxm.plan.turn_planner import TurnPlanner
from yxm.plan.models import TurnPlan, ClarifyReason
from yxm.task.handler import TaskHandler
from yxm.plan.turn_validator import TurnPlanValidator
from yxm.knowledge.handler import KnowLedgeHandler
from yxm.clarify.responder import ClarifyResponder
from yxm.task.flow.flows import FlowsList
from yxm.task.command.models import SetSlotsCommand
from yxm.task.flow.steps import CollectFlowStep
from yxm.chitchat.handler import ChitChatHandler

class DialogueEngine:
    def __init__(
            self,
            turn_planner: TurnPlanner,
            task_handler: TaskHandler,
            knowledge_handler: KnowLedgeHandler,
            chitchat_handler: ChitChatHandler,
            clarify_responder: ClarifyResponder,
            turn_plan_validator: TurnPlanValidator
    ) -> None:
        self.turn_planner = turn_planner
        self.task_handler = task_handler
        self.knowledge_handler = knowledge_handler
        self.chitchat_handler = chitchat_handler
        self.clarify_responder = clarify_responder
        self.turn_plan_validator = turn_plan_validator
    async def process_message(self,dialogue_state:DialogueState,user_message:UserMessage) -> ProcessResult:
        # 根据user_message的内容，调用LLM进行路由，判断需要执行哪条轨道（业务流程、RAG检索、闲聊）然后执行某一步
        # 1.准备session（如果没有就创建，有就获取）
        self._prepare_session(dialogue_state)

        # 2.开启本轮会话（创建Turn对象）
        self._begin_turn(dialogue_state,user_message)

        # 3.判断消息类型
        messages: list[BotMessage] = []
        if user_message.type is MessageType.TEXT:
            messages = await self._handle_text_message(dialogue_state)

        else:
            # 对象处理
            dialogue_state.set_focused_object(user_message.object)
            messages = await self._handle_object_message(user_message,dialogue_state)


        # 4.提交本轮记录
        # 4.1将ai客服消息写入到pending_turn
        dialogue_state.pending_turn.bot_messages.extend(messages)

        # 4.2如果没出错再把其提交到session列表中，出错了直接丢弃
        dialogue_state.commit_pending_turn()

        # 5.提交本轮记录到session，存到Session的turns列表中

        # 6.组装并返回
        return ProcessResult(
            sender_id=user_message.sender_id,
            message_id=user_message.message_id,
            messages=messages

        )

    def _prepare_session(self,dialogue_state:DialogueState):
        """
        获取或初始化session会话
        :param dia:
        :return:
        """

        # 1.获取当前会话
        current_session = dialogue_state.current_session()

        # 2.如果没有会话，则创建一个会话
        if current_session is None:
            dialogue_state.start_session()
            return

        # 3.判断会话是否过期
        now = time.time()
        if now - current_session.last_activity_at > 60 * 60 * 1:
            dialogue_state.close_current_session()
            # 重置会话状态
            dialogue_state.reset_runtime_state_for_new_session()
            dialogue_state.start_session()
        else:
            # 会话续期
            current_session.last_activity_at = now

    def _begin_turn(self, dialogue_state:DialogueState, user_message):
        dialogue_state.begin_turn(user_message)

    async def _handle_text_message(self, dialogue_state:DialogueState) -> list[BotMessage]:
        # 1.使用TurnPlanner理解用户意图（LLM）
        turn_plan: TurnPlan = await self.turn_planner.predict(dialogue_state, self.task_handler.flows,self.knowledge_handler.knowledge_intents)

        # 2.使用TurnPlanValidator处理是否存在模型理解幻觉
        validated = self.turn_plan_validator.validate(
            turn_plan,
            self.task_handler.flows,
            dialogue_state,
            self.knowledge_handler.knowledge_intents
        )
        # 校验未通过：走澄清逻辑
        if not validated.valid:
            return await self.clarify_responder.respond(dialogue_state,validated.reason)

        # 3.根据意图识别的结果执行对应的业务逻辑或者对无效意图做澄清处理
        if turn_plan.task is not None:
            return await self.task_handler.handle(
                commands=turn_plan.task.commands,
                state=dialogue_state,
            )

        elif turn_plan.knowledge is not None:
            return await self.knowledge_handler.handle(intents=turn_plan.knowledge.intents,state=dialogue_state)

        else:
            return await self.chitchat_handler.handle(state=dialogue_state)

    async def _handle_object_message(self, message:UserMessage, state:DialogueState):
        # 将对象解析成填槽命令
        commands = self._resolve_object_commands(
            message=message,
            state=state,
            flows=self.task_handler.flows,
        )

        # 判断commands命令是否已经存在（流程的步骤刚好需要你点击卡片）
        # 场景A:刚好需要补槽位且发送了object
        if commands:
            return await self.task_handler.handle(commands=commands,state=state)
        # 流程进行中,但当前不缺这个对象,点了订单:让流程按照原来节奏继续（继续问一样的话术）
        if state.active_task is not None:
            return await self.task_handler.handle(commands=[],state=state)
        # 没流程：澄清
        return await self.clarify_responder.respond(
            state=state,
            reason=ClarifyReason.OBJECT_REQUIRES_INTENT
        )

    def _resolve_object_commands(self, message:UserMessage, state:DialogueState, flows:FlowsList):

        # 1.获取聚焦对象
        # 3.1order
        focused_object = message.object
        if focused_object is None:
            return []

        # 2.获取聚焦对象类型
        object_type = focused_object.type

        # 3.判断对象类型
        if object_type == "order":
            if self._flow_has_unfilled_collect_slot(state, flows, "order_number"):
                return [SetSlotsCommand(command="set_slots", slots={"order_number": focused_object.id})]
            return []

        # 3.2product
        if object_type == "product":
            if self._flow_has_unfilled_collect_slot(state, flows, "product_id"):
                return [SetSlotsCommand(command="set_slots", slots={"product_id": focused_object.id})]
            return []

        return []



    def _flow_has_unfilled_collect_slot(self, state:DialogueState, flows:FlowsList, slot_name:str) -> bool:
        active_task = state.active_task
        if active_task is None:
            return False

        # 获取当前流程
        flow_id = active_task.flow_id
        flow = flows.get_flow_by_id(flow_id)
        if flow is None:
            return False

        # 判断槽位是否被填充过
        if active_task.slots.get(slot_name):
            return False

        # 遍历流程每一步，查找是否存在收集该槽位的步骤
        for step in flow.steps:
            if isinstance(step,CollectFlowStep) and step.slot_name == slot_name:
                return True
        return False
