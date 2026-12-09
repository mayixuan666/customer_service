from typing import Any

from yxm.domain.state import DialogueState
from yxm.task.action.base import Action, ActionResult
from yxm.infrastructure.shared import submit_refund


class RefundRequestAction(Action):
    name = "action_refund_request"

    async def run(self, state: DialogueState, action_kwargs: dict[str, Any]) -> ActionResult:

        # 1. 获取 collect 步骤填充的槽位信息（订单号、退款原因）
        slots = state.active_task.slots if state.active_task else {}
        order_number = slots.get("order_number")
        refund_reason = slots.get("refund_reason")

        if not order_number or not refund_reason:
            return ActionResult(slot_updates={
                "refund_success": False,
                "refund_error": "缺少订单号或退款原因，暂时无法提交退款申请。",
            })

        # 2. 调用中台创建退款申请
        result = await submit_refund(
            order_id=order_number,
            reason=refund_reason,
            submitted_by=state.sender_id or "system",
        )

        # 3. 失败：把中台返回的原因写入槽位，由 show_refund_result 渲染给用户
        if not result["success"]:
            return ActionResult(slot_updates={
                "refund_success": False,
                "refund_error": f"退款申请未提交成功：{result['message']}",
            })

        # 4. 成功：保存中台返回的退款申请信息
        data = result["data"]
        return ActionResult(slot_updates={
            "refund_success": True,
            "refund_request_id": data.get("request_id"),
            "refund_status": data.get("status"),
            "refund_status_desc": data.get("status_desc"),
            "refund_error": "",
        })
