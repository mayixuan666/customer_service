from pathlib import Path

from yxm.chitchat.handler import ChitChatHandler
from yxm.chitchat.responder import ChitChatResponder
from yxm.clarify.responder import ClarifyResponder
from yxm.engine.dialogue_engine import DialogueEngine
from yxm.knowledge.handler import KnowLedgeHandler
from yxm.knowledge.intents import KNOWLEDGE_INTENTS
from yxm.knowledge.providers import ProductAPIProvider, OrderAPIProvider, FAQProvider, RAGProvider
from yxm.knowledge.registry import KnowledgeProviderRegistry
from yxm.knowledge.responder import KnowledgeResponder
from yxm.plan.turn_planner import TurnPlanner
from yxm.plan.turn_validator import TurnPlanValidator
from yxm.task.action.builder import build_action_runner
from yxm.task.command.processor import CommandProcessor
from yxm.task.flow.executor import FlowExecutor
from yxm.task.flow.loader import FlowLoader
from yxm.task.handler import TaskHandler


def build_dialogue_engine():
    base_path = Path(__file__).parents[2]
    user_flow_path = base_path / "flow_config" / "user_flows.yml"
    system_flow_path = base_path / "flow_config" / "system_flows.yml"
    loader = FlowLoader()
    flows_list = loader.load_many([user_flow_path, system_flow_path])

    return DialogueEngine(

        turn_planner=TurnPlanner(),
        task_handler=TaskHandler(
            flows=flows_list,
            command_processor=CommandProcessor(),
            action_runner=build_action_runner(),
            flow_executor=FlowExecutor()),

        knowledge_handler=KnowLedgeHandler(

            knowledge_intents=KNOWLEDGE_INTENTS,

            # TODO 优化成动态读取KnowledgeProvider的子类的形式
            provider_registry = KnowledgeProviderRegistry(providers = [
                ProductAPIProvider(),OrderAPIProvider(),FAQProvider(),RAGProvider()
            ]),

            knowledge_responder = KnowledgeResponder()

        ),
        chitchat_handler=ChitChatHandler(ChitChatResponder()),
        clarify_responder=ClarifyResponder(),
        turn_plan_validator=TurnPlanValidator(),
    )