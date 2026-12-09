from typing import List

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

from yxm.domain.messages import UserMessage,BotMessage
from yxm.domain.state import Turn
from yxm.infrastructure.llm import llm
from yxm.prompts.history_builder import HistoryBuilder
from yxm.prompts.loader import load_prompt



class ChitChatResponder:
    async def respond(self,user_message: UserMessage,recent_turns: list[Turn]):
       # 1.将用户消息转成字符串
        user_message = HistoryBuilder._render_user_message(user_message)
       # 2.组装聊天记录
        history = HistoryBuilder.build(recent_turns)
        # 3.加载提示词模板
        prompt_text = load_prompt("chitchat_respond")
        prompt = PromptTemplate.from_template(template=prompt_text, template_format="jinja2")
        chain = prompt | llm | StrOutputParser()
        response = await chain.ainvoke({
            "user_message": user_message,
            "history": history,
        })
        return [BotMessage(text=response)]