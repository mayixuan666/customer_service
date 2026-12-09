from typing import Dict
from yxm.knowledge.intents import KnowledgeIntent
from yxm.domain.messages import BotMessage
from yxm.knowledge.registry import KnowledgeProviderRegistry
from yxm.knowledge.responder import KnowledgeResponder
from yxm.domain.state import DialogueState
from yxm.knowledge.providers import KnowledgeChunk

class KnowLedgeHandler:

    def __init__(
            self,
            knowledge_intents: Dict[str, KnowledgeIntent],
            provider_registry:KnowledgeProviderRegistry,
            knowledge_responder:KnowledgeResponder):

        self.knowledge_intents = knowledge_intents
        self.provider_registry = provider_registry
        self.knowledge_responder = knowledge_responder

    async def handle(self,intents:list[str],state:DialogueState) -> list[BotMessage]:
        chunks : list[KnowledgeChunk] = []
        provider_ids: list[str] = self._get_provider_ids_by_intents(intents)

        for provider_id in provider_ids:
            provider = self.provider_registry.get(provider_id)
            current_chunks = await provider.retrieve(state)
            chunks.extend(current_chunks)
        return await self.knowledge_responder.respond(
            user_message=state.pending_turn.user_message,
            chunks=chunks,
            recent_turns=state.current_session().turns
        )


    def _get_provider_ids_by_intents(self, intents:list[str]):
        provider_ids:list[str] = []
        for intent in intents:
            provider_ids.extend(self.knowledge_intents[intent].provider_ids)

        return list(set(provider_ids))