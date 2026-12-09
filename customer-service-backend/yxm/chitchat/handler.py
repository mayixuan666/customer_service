from yxm.chitchat.responder import ChitChatResponder
from yxm.domain.state import DialogueState
from yxm.domain.messages import BotMessage

class ChitChatHandler:

    def __init__(self,responder:ChitChatResponder):
        self.responder = responder

    async def handle(self, state: DialogueState) -> list[BotMessage]:
        pending_turn = state.pending_turn
        user_message = pending_turn.user_message
        # 获取之前的会话轮次
        recent_turns = state.current_session().turns

        return await self.responder.respond(
            user_message=user_message,
            recent_turns=recent_turns,
        )