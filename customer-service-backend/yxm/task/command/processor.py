from typing import List
from yxm.task.command.models import Command,SetSlotsCommand,StartFlowCommand,CancelFlowCommand,ResumeFlowCommand
from yxm.domain.state import DialogueState
from yxm.task.flow.flows import FlowsList
from yxm.domain.contexts import StartedSystemContext, InterruptedSystemContext, ResumedSystemContext, \
    CanceledSystemContext, TaskContext


class CommandProcessor:
    def run(self,commands:List[Command],state:DialogueState,flows:FlowsList):
        # 将命令应用到state
        for command in commands:
            self._apply(command,state,flows)

    def _apply(self, command:Command, state:DialogueState, flows:FlowsList):

        if isinstance(command, StartFlowCommand):
            self._handle_start_flow(command, state, flows)
        elif isinstance(command, SetSlotsCommand):
            self._handle_set_slots(command, state)
        elif isinstance(command, CancelFlowCommand):
            self._handle_cancel_flow(state, flows)
        elif isinstance(command, ResumeFlowCommand):
            self._handle_resume_flow(command, state, flows)

    @staticmethod
    def _readable_flow_name(flow_id: str, flows: FlowsList) -> str:
        flow = flows.get_flow_by_id(flow_id)
        return flow.name if flow else flow_id


    @staticmethod
    def _activate_started_system_flow(
            state: DialogueState,
            flows: FlowsList,
            started_flow_id: str,
            started_flow_name: str
    ):
        """"
        激活开始流程的过场白
        """
        flow = flows.get_flow_by_id("system_task_started")
        state.start_active_system_task(StartedSystemContext(
            # flow_id=flow.id,
            step_id=flow.start_step().id,
            started_flow_id=started_flow_id,
            started_flow_name=started_flow_name,
        ))

    @staticmethod
    def _activate_interrupted_system_flow(
            state: DialogueState,
            flows: FlowsList,
            interrupted_flow_id: str,
            interrupted_flow_name: str,
            started_flow_id: str,
            started_flow_name: str
    ):
        """"
        激活打断流程的过场白
        """

        flow = flows.get_flow_by_id("system_task_interrupted")
        state.start_active_system_task(InterruptedSystemContext(
            # flow_id=flow.id,
            step_id=flow.start_step().id,
            interrupted_flow_id=interrupted_flow_id,
            interrupted_flow_name=interrupted_flow_name,
            started_flow_id=started_flow_id,
            started_flow_name=started_flow_name
        ))

    @staticmethod
    def _activate_resumed_system_flow(
            state: DialogueState,
            flows: FlowsList,
            resumed_flow_id: str,
            resumed_flow_name: str
    ):
        """"
        激活恢复流程的过场白
        """
        flow = flows.get_flow_by_id("system_task_resumed")
        state.start_active_system_task(ResumedSystemContext(
            # flow_id=flow.id,
            step_id=flow.start_step().id,
            resumed_flow_id=resumed_flow_id,
            resumed_flow_name=resumed_flow_name
        ))

    @staticmethod
    def _activate_canceled_system_flow(
            state: DialogueState,
            flows: FlowsList,
            canceled_flow_id: str,
            canceled_flow_name: str):
        """"
        激活取消流程的过场白
        """
        flow = flows.get_flow_by_id("system_task_canceled")
        state.start_active_system_task(CanceledSystemContext(
            # flow_id=flow.id,
            step_id=flow.start_step().id,
            canceled_flow_id=canceled_flow_id,
            canceled_flow_name=canceled_flow_name
        ))

    def _handle_start_flow(self, command: StartFlowCommand, state: DialogueState, flows: FlowsList) -> None:
        """
        开启业务任务
        :param command:
        :param state:
        :param flows:
        :return:
        """

        # 清除当前系统流程
        state.end_active_system_task()

        # 防御:不允许直接启动 system_ 开头的内部流程
        if command.flow.startswith("system_"):
            raise ValueError(f"不能直接启动系统流程：'{command.flow}'")

        # 校验:流程必须存在
        target_flow = flows.get_flow_by_id(command.flow)
        if target_flow is None:
            raise ValueError(f"未知流程：'{command.flow}'.")

        # 校验:流程必须有起点
        start_step = target_flow.start_step()
        if start_step is None:
            raise ValueError(f"流程 '{command.flow}' 没有开始步骤")

        active_task = state.active_task

        # ===== 情况一:当前有活跃任务 =====
        if active_task is not None:

            # ① 同一个流程：不重复启动
            if active_task.flow_id == command.flow:
                return

            # 不是同一个流程：把当前任务放进暂停栈
            state.interrupted_active_task()

            # ③ 试着从暂停栈恢复要开的流程
            resumed = state.resumed_active_task(command.flow)
            if not resumed:
                # ② 要开的流程不在暂停栈 → 新建
                state.start_active_task(TaskContext(flow_id=command.flow, step_id=start_step.id))

            # 激活"打断"过场
            interrupted_flow_id = active_task.flow_id
            interrupted_flow_name = self._readable_flow_name(active_task.flow_id, flows)
            started_flow_id = command.flow
            started_flow_name = self._readable_flow_name(command.flow, flows)
            self._activate_interrupted_system_flow(
                state, flows, interrupted_flow_id, interrupted_flow_name,
                started_flow_id, started_flow_name)

            return

        # ===== 情况二:当前没有活跃任务 =====
        # ④ 试着恢复同名任务
        resumed = state.resumed_active_task(command.flow)
        if resumed:
            # 要开的流程在暂停栈 → 激活"恢复"过场
            self._activate_resumed_system_flow(
                state, flows, command.flow, self._readable_flow_name(command.flow, flows)
            )
            return

        # ⑤ 要开的流程从没做过 → 新建
        state.start_active_task(TaskContext(flow_id=command.flow, step_id=start_step.id))
        self._activate_started_system_flow(
            state, flows, command.flow, self._readable_flow_name(command.flow, flows)
        )

    def _handle_start_flow_v1(self, command: StartFlowCommand, state: DialogueState, flows: FlowsList) -> None:
        """
        开启业务任务-基础版
        :param command:
        :param state:
        :param flows:
        :return:
        """

        # 1. 激活业务任务
        flow_id = command.flow
        target_flow = flows.get_flow_by_id(flow_id)
        start_step = target_flow.start_step()
        state.start_active_task(TaskContext(flow_id=flow_id, step_id=start_step.id))

        # 2. 激活系统流程："开始"过场
        self._activate_started_system_flow(
            state, flows, flow_id, self._readable_flow_name(flow_id=flow_id, flows=flows),
        )

    def _handle_set_slots(self, command:SetSlotsCommand, state:DialogueState):
        if state.active_task:
            state.set_slots(command.slots)

    def _handle_cancel_flow(self, state:DialogueState, flows:FlowsList):
        active_task = state.active_task
        state.cancel_active_task()
        canceled_flow_id = active_task.flow_id
        canceled_flow_name = self._readable_flow_name(canceled_flow_id,flows)
        self._activate_canceled_system_flow(
            state,flows,
            canceled_flow_id,
            canceled_flow_name
        )

    def _handle_resume_flow(self, command:ResumeFlowCommand, state:DialogueState, flows:FlowsList):
        # ===================阶段1：找到要恢复的流程===================
        if command.flow is not None:
            # 指名恢复:用户明确说了恢复哪个
            target_flow = flows.get_flow_by_id(command.flow)
            if target_flow is None:
                raise ValueError(f"未知流程 {command.flow}")

            # 确定要恢复的任务
            target_flow_id = command.flow
            target_flow_name = target_flow.name
        else:
            # 不指名恢复:用户只说"继续刚才的" → 取暂停栈栈顶(最近挂起的)
            if not state.paused_tasks:
                return

            # 确定要恢复的任务
            top_paused = state.paused_tasks[-1]
            target_flow_id = top_paused.flow_id
            target_flow_name = self._readable_flow_name(target_flow_id, flows)

        # ===================阶段2：恢复流程===================

        # 获取激活的任务
        active_task = state.active_task

        # 有激活任务
        if active_task is not None:

            # 分支1：有活跃任务，并且活跃任务就是要恢复的任务
            if active_task.flow_id == target_flow_id:
                return

            # 获取要被打断的任务的基本信息
            interrupted_flow_id = active_task.flow_id
            interrupted_flow_name = self._readable_flow_name(interrupted_flow_id, flows)

            # 将当前任务放在paused列表中
            state.interrupted_active_task()


            # 分支2：恢复目标任务失败,新来的任务不是paused中的
            if not state.resumed_active_task(target_flow_id):
                # 当恢复失败的时候，做回退（撤销interrupt）
                state.resumed_active_task()
                return

            # 分支3：激活interrupted过场
            self._activate_interrupted_system_flow(
                state, flows,
                interrupted_flow_id, interrupted_flow_name,
                target_flow_id, target_flow_name
            )

        # 没有激活任务
        else:

            # 如果恢复失败则退出（例如，用户指定了一个没有挂起的任务）
            if not state.resumed_active_task(target_flow_id):
                return

            # 分支4：激活恢复任务的系统过场
            self._activate_resumed_system_flow(
                state, flows,
                target_flow_id, target_flow_name
            )


