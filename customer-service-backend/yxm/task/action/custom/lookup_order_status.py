from typing import Any

from yxm.domain.state import DialogueState
from yxm.task.action.base import Action, ActionResult
from yxm.infrastructure.shared import fetch_order


class LookupOrderStatusAction(Action):
    name = "action_lookup_order_status"

    async def run(self, state: DialogueState, action_kwargs: dict[str, Any]) -> ActionResult:


        # 1.获取上一个步骤填充的槽位信息（订单号）
        order_number = state.active_task.slots.get("order_number")

        # 2.根据订单号查询订单
        data = await fetch_order(order_number)

        # 3.更新槽位信息（ActionResult的slot_updates
        if data is None:
            return ActionResult(slot_updates={
                "order_status": "查询失败",
                "order_summary": "暂时无法查到该订单信息，请稍后再试。",
            })

        # 将订单数据拼成一句摘要
        amount = data.get("amount")
        items = data.get("items")

        # 处理商品标题，兼容空列表场景
        suffix = "" if len(items) == 1 else "等"
        title_part = f"商品：{items[0].get('title')}{suffix}。"

        order_summary = f"订单金额 ¥{amount}。{title_part}"

        return ActionResult(
            slot_updates={
                "order_status": data.get("status_desc") or data.get("status"),
                "order_summary": order_summary
            }
        )