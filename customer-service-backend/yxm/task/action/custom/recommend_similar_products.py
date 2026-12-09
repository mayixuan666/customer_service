from typing import Any

from yxm.domain.state import DialogueState
from yxm.task.action.base import Action, ActionResult
from yxm.infrastructure.shared import fetch_product

class RecommendSimilarProductsAction(Action):
    name = "action_recommend_similar_products"

    async def run(self, state: DialogueState, action_kwargs: dict[str, Any]) -> ActionResult:

        product_id = state.active_task.slots.get("product_id")
        data = await fetch_product(product_id)

        #TODO 调用搜索能力，实现相似商品的推荐

        if data is None:
            return ActionResult(slot_updates={
                "product_title": "暂时无法查到商品，请稍后再试。",
            })

        return ActionResult(slot_updates={
            "product_title": data.get("title")
        })