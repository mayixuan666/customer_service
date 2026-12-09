from idlelib import history
from typing import Any

from jinja2 import Template
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

from yxm.domain.state import DialogueState
from yxm.prompts.history_builder import HistoryBuilder
from yxm.task.action.base import Action, ActionResult
from yxm.domain.messages import BotMessage
from yxm.infrastructure.llm import llm

class ActionResponse(Action):
    """生成ai和用户的而返回信息"""
    name = "action_response"

    async def run(self, state: DialogueState, action_kwargs: dict[str, Any]) -> ActionResult:

        # 获取mode
        mode = action_kwargs.get("mode","static")
        if mode == "static":
            text = action_kwargs["text"]
            render_text = self._render_text(text,state)
            return ActionResult(messages=[BotMessage(text=render_text)])

        if mode == "rephrase":
            text = action_kwargs["text"]
            render_text = self._render_text(text,state)
            # 用模型将参考回复进行重写
            prompt_text = action_kwargs["prompt"]
            message = await self._call_llm(prompt_text,state,render_text)
            return ActionResult(messages=[BotMessage(text=message)])

        if mode == "generate":
            prompt_text = action_kwargs["prompt"]
            message = await self._call_llm(prompt_text, state)
            return ActionResult(messages=[BotMessage(text=message)])

        return ActionResult()


    def _render_text(self, text:str, state:DialogueState) -> str:

        tpl = Template(text)
        result = tpl.render(
            slots=state.active_task.slots if state.active_task else {},
            context=state.active_system_task or state.active_task
        )
        return result

    async def _call_llm(self, prompt_text:str, state:DialogueState, render_text:str = "") -> str:
        """使用llm对rendered_text进行重写"""
        prompt = PromptTemplate.from_template(prompt_text)
        chain = prompt | llm | StrOutputParser()
        history = HistoryBuilder.build(state.current_session().turns)
        user_message = HistoryBuilder.render_user_message(state.pending_turn.user_message)
        bot_message = await chain.ainvoke({
            "history":history,
            "user_message":user_message,
            "current_response":render_text
        })
        return bot_message
