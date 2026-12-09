import json
from typing import Dict, Any

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate

from yxm.plan.models import TurnPlan
from yxm.domain.state import DialogueState
from yxm.task.flow.flows import FlowsList
from yxm.prompts.history_builder import HistoryBuilder
from yxm.prompts.loader import load_prompt
from yxm.infrastructure.llm import llm
from yxm.knowledge.intents import KnowledgeIntent


class TurnPlanner:
    """
    意图分析器
    作用：根据自然语言 调用LLM 分析轨道类型
    """

    async def predict(self, state: DialogueState, flow_list: FlowsList,intends:Dict[str,KnowledgeIntent]) -> TurnPlan:
        """

        :param state:
        :return: 返回值是什么?(分析:定义数据模型)
        """

        # 1. 构建提示词
        inputs_prompt = self._build_prompt_inputs(state, flow_list,intends)

        # 2. 调用LLM模型
        turn_plan = await  self._predict_from_prompt_inputs(inputs_prompt)

        return turn_plan

    def _build_prompt_inputs(self, state: DialogueState, flow_list: FlowsList,intends:Dict[str,KnowledgeIntent]) -> Dict[str, Any]:
        """
        构建提示词输入参数
        :param state:
        :param flows_list:
        :return:
        """
        # 1. 用户消息
        user_msg = HistoryBuilder.render_user_message(state.pending_turn.user_message)

        # 2. 历史对话(当前session的turns:后10轮：最近的10轮) 。历史对话取多少 取哪些：动态策略
        current_conversation = HistoryBuilder.build(state.current_session().turns[-10:])

        # 3. 当前激活任务(业务任务)
        active_task_json = json.dumps(
            state.active_task.model_dump(mode="json"),ensure_ascii=False
        ) if state.active_task is not None else None

        # 4. 中断任务
        interrupted_tasks_json = json.dumps(
            [paused_task.model_dump(mode="json") for paused_task in state.paused_tasks],
            ensure_ascii=False
        )

        # 5. 页面点击卡片获取的信息
        focused_object_json = json.dumps(state.focused_object.model_dump(mode="json")) if state.focused_object is not None else None
        # 6. 流程清单
        flows_data = []
        for flow in flow_list.flows:
            flow_dict = flow.model_dump(mode="json")
            flow_dict.pop("steps", None)  # 直接删掉 steps，第二个参数 None 表示没有也不报错
            flows_data.append(flow_dict)
        flows_dict = {"flows": flows_data}  #列表转字典
        available_flows_json = json.dumps(flows_dict, ensure_ascii= False)   #字典转json

        # 7.知识意图清单
        knowledge_intents_json = json.dumps(
            [{"id": intend.id, "description": intend.description} for intend in intends.values()],
            ensure_ascii=False
        )


        return {
            "user_message": user_msg,
            "current_conversation": current_conversation,
            "active_task_json": active_task_json,
            "interrupted_tasks_json": interrupted_tasks_json,
            "focused_object_json": focused_object_json,
            "available_flows_json": available_flows_json,
            "knowledge_intents_json": knowledge_intents_json
        }

    async def _predict_from_prompt_inputs(self, inputs_prompt: Dict[str, Any]) -> TurnPlan:
        """
        1. 加载提示词模板
        2. 格式化模版
        3. 调用模型
        :param inputs_prompt:
        :return:
        """

        prompt_template_text = load_prompt("turn_plan")

        prompt_template = PromptTemplate.from_template(template=prompt_template_text, template_format="jinja2")

        # LangChain 的链式写法
        chain = prompt_template | llm | JsonOutputParser()

        llm_response_dict: Dict[str, Any] = await chain.ainvoke(inputs_prompt)

        return TurnPlan.from_dict(llm_response_dict)