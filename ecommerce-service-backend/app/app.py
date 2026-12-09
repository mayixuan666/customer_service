from __future__ import annotations

import json

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse

from app.api import router


openapi_tags = [
    {
        "name": "系统",
        "description": "服务可用性与基础检查接口。",
    },
    {
        "name": "用户",
        "description": "查询用户相关的订单列表和商品列表。",
    },
    {
        "name": "订单",
        "description": "订单详情、订单状态、物流信息，以及订单相关操作请求。",
    },
    {
        "name": "商品",
        "description": "商品详情查询接口。",
    },
]


app = FastAPI(
    title="Atguigu 电商业务服务",
    version="0.1.0",
    description="为 atguigu 客服项目提供订单、物流、商品与订单操作能力的示例电商服务。",
    openapi_tags=openapi_tags,
)


_LOCATION_LABELS = {
    "body": "请求体",
    "path": "路径参数",
    "query": "查询参数",
    "header": "请求头",
    "cookie": "Cookie",
}

_ERROR_TYPE_MESSAGES = {
    "missing": "缺少必填字段",
    "string_type": "必须是字符串",
    "string_parsing": "必须是字符串",
    "int_type": "必须是整数",
    "int_parsing": "无法解析为整数",
    "float_type": "必须是数字",
    "float_parsing": "无法解析为数字",
    "bool_type": "必须是布尔值",
    "bool_parsing": "无法解析为布尔值",
    "list_type": "必须是数组",
    "dict_type": "必须是对象",
    "json_invalid": "不是合法的 JSON",
    "model_attributes_type": "格式不正确",
    "value_error": "取值不合法",
    "enum": "取值不在允许范围内",
    "greater_than": "小于允许的最小值",
    "greater_than_equal": "小于允许的最小值",
    "less_than": "大于允许的最大值",
    "less_than_equal": "大于允许的最大值",
    "string_too_short": "长度不足",
    "string_too_long": "长度超出限制",
    "extra_forbidden": "包含不允许的字段",
}


def _to_json_safe(value):
    """把校验错误中的值转换成可 JSON 序列化的形式。"""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)


def _sanitize_error(error: dict) -> dict:
    ctx = error.get("ctx")
    if isinstance(ctx, dict):
        ctx = {key: _to_json_safe(value) for key, value in ctx.items()}
    else:
        ctx = _to_json_safe(ctx)
    return {
        "loc": list(error.get("loc", ())),
        "type": error.get("type"),
        "msg": error.get("msg"),
        "input": _to_json_safe(error.get("input")),
        "ctx": ctx,
    }


def _format_field(loc: list) -> str:
    parts: list[str] = []
    for item in loc:
        if isinstance(item, int):
            parts.append(f"[{item}]")
        elif parts:
            parts.append(f".{item}")
        else:
            parts.append(str(item))
    return "".join(parts)


def _format_validation_error(error: dict) -> str:
    loc = list(error.get("loc", ()))
    source = _LOCATION_LABELS.get(loc[0], "参数") if loc else "参数"
    if loc and loc[0] in _LOCATION_LABELS:
        loc = loc[1:]

    if error.get("type") == "json_invalid":
        return f"{source}不是合法的 JSON，请检查格式"

    field = _format_field(loc)
    reason = _ERROR_TYPE_MESSAGES.get(error.get("type"), error.get("msg") or "参数不合法")
    if field:
        return f"{source}字段 {field}：{reason}"
    return f"{source}{reason}"


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = [_sanitize_error(error) for error in exc.errors()]
    messages = [_format_validation_error(error) for error in errors]
    if messages:
        message = "请求参数校验失败：" + "；".join(messages) + "。"
    else:
        message = "请求参数校验失败。"

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=jsonable_encoder(
            {
                "code": status.HTTP_422_UNPROCESSABLE_ENTITY,
                "message": message,
                "data": {"errors": errors},
            }
        ),
    )


def custom_openapi():
    """把 /docs 中默认的 422 英文示例替换成项目统一的响应结构。"""
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        tags=openapi_tags,
    )

    validation_error_response = {
        "description": "请求参数校验失败",
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/ApiResponse"},
                "example": {
                    "code": 422,
                    "message": "请求参数校验失败：请求体字段 reason：缺少必填字段。",
                    "data": {
                        "errors": [
                            {
                                "loc": ["body", "reason"],
                                "type": "missing",
                                "msg": "Field required",
                                "input": {},
                                "ctx": {},
                            }
                        ]
                    },
                },
            }
        },
    }

    for path_operations in openapi_schema.get("paths", {}).values():
        for operation in path_operations.values():
            if not isinstance(operation, dict):
                continue
            responses = operation.get("responses")
            if responses and "422" in responses:
                responses["422"] = validation_error_response

    app.openapi_schema = openapi_schema
    return openapi_schema


app.openapi = custom_openapi

app.include_router(router)
