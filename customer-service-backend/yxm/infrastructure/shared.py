from urllib.parse import quote

from yxm.infrastructure import http_client
from yxm.conf.config import settings

def _base_url() -> str:
    return settings.commerce_api_base_url.rstrip("/")

def _extract_data(result:dict | None) -> dict | None:
    data = result.get("data") if isinstance(result,dict) else None
    # 若数据库中没有这个订单也返回字典格式（如{订单不存在}），但是.get("data")返回None，故也可return data
    return data if isinstance(data,dict) else None

async def fetch_order(order_id:str) -> dict | None:
    """获取订单信息"""
    try:
        # 调用API
        result = await http_client.http_client.get(f'{_base_url()}/orders/{quote(order_id,safe="")}')
        # 解析data
        return _extract_data(result.json())

    except Exception:
        return None

async def fetch_logistics(order_id:str) -> dict | None:
    """获取物流信息"""
    try:
        result = await http_client.http_client.get(f'{_base_url()}/orders/{quote(order_id,safe="")}/logistics')
        return _extract_data(result.json())

    except Exception:
        return None

async def fetch_product(product_id:str) -> dict | None:
    """获取商品信息"""
    try:
        result = await http_client.http_client.get(f'{_base_url()}/products/{quote(product_id, safe="")}')
        return _extract_data(result.json())

    except Exception:
        return None


async def submit_refund(order_id: str, reason: str, submitted_by: str = "system") -> dict:
    """
    提交退款申请（中台接口：POST /orders/{order_id}/refund-applications）

    :return: 成功 {"success": True, "data": {...}}；失败 {"success": False, "message": "..."}
    """
    try:
        result = await http_client.http_client.post(
            f'{_base_url()}/orders/{quote(order_id, safe="")}/refund-applications',
            json={"submitted_by": submitted_by, "reason": reason},
        )
    except Exception:
        return {"success": False, "message": "暂时无法连接退款服务，请稍后再试。"}

    try:
        payload = result.json()
    except Exception:
        payload = None

    if result.is_error:
        detail = None
        if isinstance(payload, dict):
            detail = payload.get("detail") or payload.get("message")
        return {
            "success": False,
            "message": detail or f"退款申请提交失败（HTTP {result.status_code}）。",
        }

    data = _extract_data(payload)
    if data is None:
        return {"success": False, "message": "退款申请提交失败，请稍后再试。"}

    return {"success": True, "data": data}




if __name__ == '__main__':
    order_id = "A-2026/04/08-002"
    print(f'{_base_url()}/orders/{quote(order_id,safe="")}')