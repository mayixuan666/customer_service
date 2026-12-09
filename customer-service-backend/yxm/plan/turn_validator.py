from typing import Dict, List

from yxm.domain.state import DialogueState
from yxm.plan.models import TurnPlan,TurnPlanValidationResult,ClarifyReason
from yxm.task.flow.flows import FlowsList
from yxm.task.command.models import SetSlotsCommand,StartFlowCommand,ResumeFlowCommand,CancelFlowCommand
from yxm.knowledge.intents import KnowledgeIntent

class TurnPlanValidator:

    def validate(self,turn_plan: TurnPlan,flow_list: FlowsList,state: DialogueState,intents: Dict[str, KnowledgeIntent]) -> TurnPlanValidationResult:

        # 1. 获取当前激活的轨道
        active_tracks = self._active_tracks(turn_plan)

        # 2.是否没有命中轨道
        if not active_tracks:
            return self._reject(ClarifyReason.MISSING_TRACK)

        # 3.是否命中多个轨道
        if len(active_tracks) > 1:
            return self._reject(ClarifyReason.MULTIPLE_TRACKS)

        # 4.获取命中的这一个轨道
        active_track = active_tracks[0]

        # 判断是哪一条轨道
        if active_track == "task":
            return self._validate_task(turn_plan,flow_list)
        elif active_track == "knowledge":
            return self._validate_knowledge(state,turn_plan,intents)
        # chitchat不用处理
        return TurnPlanValidationResult(valid=True)

    @staticmethod
    def _active_tracks( turn_plan:TurnPlan):
        active_tracks:List[str] = []
        if turn_plan.task is not None:
            active_tracks.append("task")
        if turn_plan.knowledge is not None:
            active_tracks.append("knowledge")
        if turn_plan.chitchat is not None:
            active_tracks.append("chitchat")
        return active_tracks

    @staticmethod
    def _reject(reason:ClarifyReason):
        return TurnPlanValidationResult(
            valid=False,
            reason=reason
        )

    def _validate_task(self, turn_plan:TurnPlan, flow_list:FlowsList):
        """
        task轨道的四重盘段
        :param turn_plan:
        :param flow_list:
        :return:
        """
        task_plan = turn_plan.task
        # 1.command不能为空
        if not task_plan.commands:
            return self._reject(ClarifyReason.MISSING_TASK_COMMANDS)
        # 2.模型编一个command
        allowed = (StartFlowCommand,ResumeFlowCommand,CancelFlowCommand,SetSlotsCommand)
        if not all(isinstance(cmd,allowed) for cmd in task_plan.commands):
            return self._reject(ClarifyReason.INVALID_TASK_COMMANDS)
        # 不能同时开启多个任务
        start_commands =[cmd for cmd in task_plan.commands if isinstance(cmd,StartFlowCommand)]
        if len(start_commands) > 1:
            return self._reject(ClarifyReason.MULTIPLE_TASK_FLOWS)
        # 模型编了一个flow
        if start_commands:
            flow_name = start_commands[0].flow
            flow = flow_list.get_flow_by_id(flow_name)
            if flow is None:
                return self._reject(ClarifyReason.UNKNOWN_TASK_FLOW)
        return TurnPlanValidationResult(valid=True)

    def _validate_knowledge(self, state:DialogueState, turn_plan:TurnPlan, intents:KnowledgeIntent) -> TurnPlanValidationResult:
        knowledge_plan = turn_plan.knowledge
        # 模型没有识别出意图
        if not knowledge_plan.intents:
            return  self._reject(ClarifyReason.MISSING_KNOWLEDGE_INTENT)
        for intent in knowledge_plan.intents:
            # 获取意图元数据
            focused_object = state.focused_object
            intent_meta = intents[intent]
            requires_object = intent_meta.requires_object
            if requires_object is not None:
                if focused_object is None or focused_object.type != requires_object:
                    return self._reject(ClarifyReason.MISSING_FOCUSED_OBJECT)
        return TurnPlanValidationResult(valid=True)

