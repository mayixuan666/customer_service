# 电商小二（Customer Service Backend）

> 一个基于 **FastAPI + LangChain** 的智能电商客服后端。以「意图路由 + 流程编排」为核心，支持业务办理（查订单、查物流、申请退款）、信息咨询（FAQ / RAG / 中台 API）、闲聊三大轨道，并具备澄清、任务中断/挂起/恢复等完整多轮对话能力。

---

## 目录

- [功能特性](#功能特性)
- [技术栈](#技术栈)
- [整体架构](#整体架构)
- [核心概念](#核心概念)
- [项目结构](#项目结构)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [HTTP API](#http-api)
- [流程（Flow）配置指南](#流程flow配置指南)
- [扩展指南](#扩展指南)
- [外部中台接口契约](#外部中台接口契约)
- [现状与后续规划](#现状与后续规划)

---

## 功能特性

- **三轨道意图路由**：由 LLM 将用户消息判定为 `task`（业务办理）/ `knowledge`（信息咨询）/ `chitchat`（闲聊）三类，并生成结构化 `TurnPlan`。
- **防幻觉校验**：`TurnPlanValidator` 对 LLM 输出做二次校验（轨道冲突、命令合法、流程存在、槽位依赖对象等），校验失败自动进入澄清。
- **配置驱动的业务流程**：业务流程以 YAML 描述（步骤 / 槽位 / 跳转），新增业务无需改动引擎代码。
- **状态机式对话编排**：`start` / `action` / `collect` / `end` 四类步骤配合静态边、条件边、兜底边推进流程。
- **任务生命周期管理**：支持任务开始、中断（挂起）、恢复（指名/最近）、取消，并配套系统"过场白"。
- **对象消息（卡片）支持**：前端点击订单/商品卡片时，可自动补槽或触发澄清。
- **多来源知识检索**：商品/订单信息走中台 API，政策类问题预留 FAQ 与 RAG Provider 插槽。
- **会话持久化**：对话状态整体序列化为 JSON 存入 MySQL，按 `sender_id` 做 Upsert；会话 1 小时超时自动换新。
- **提示词模板化**：基于 Jinja2 模板，集中管理路由、回复、澄清等 Prompt。
- **Action 自动注册**：扫描 `task/action/custom` 包自动注册自定义动作。

---

## 技术栈

| 分类 | 选型 |
| --- | --- |
| 语言 / 运行时 | Python 3.12+ |
| Web 框架 | FastAPI + Uvicorn |
| LLM 编排 | LangChain、langchain-openai（OpenAI 兼容协议，默认通义千问 `qwen-plus`） |
| 提示词 | Jinja2 |
| 数据校验 | Pydantic v2、pydantic-settings |
| 数据库 | MySQL + SQLAlchemy 2.0（异步驱动 `asyncmy` / `aiomysql`） |
| HTTP 客户端 | httpx（异步连接池） |
| 流程配置 | PyYAML |
| 包管理 | uv（`uv.lock`） |

---

## 整体架构

采用清晰的分层架构，依赖自上而下：

```
API 层 (routers / schemas)
   │  HTTP 请求/响应模型
   ▼
Service 层 (DialogueService)
   │  读写状态 + 驱动引擎
   ▼
Engine 层 (DialogueEngine)
   │  会话/轮次管理 + 三轨道分发 + 校验 + 澄清
   ├─────────────┬──────────────┬──────────────┐
   ▼             ▼              ▼              ▼
TaskHandler   KnowledgeHandler  ChitChatHandler  ClarifyResponder
   │             │              │
   ▼             ▼              ▼
CommandProcessor / FlowExecutor / ActionRunner   Knowledge Providers    LLM
   │
   ▼
Repository 层 (DialogueStateRepository) ──► MySQL
Infrastructure (llm / http_client / database / shared)
```

### 一次请求的处理链路

```mermaid
flowchart TD
    A["POST /api/chat"] --> B[Build UserMessage]
    B --> C["DialogueService.process_message"]
    C --> D["Repository.load_state(sender_id)"]
    D --> E["DialogueEngine.process_message"]
    E --> F["_prepare_session: 1h 超时判断"]
    F --> G["_begin_turn: 创建 pending_turn"]
    G --> H{消息类型}
    H -->|text| I["TurnPlanner.predict (LLM 路由)"]
    I --> J["TurnPlanValidator 校验"]
    J -->|invalid| K["ClarifyResponder 澄清"]
    J -->|valid: task| L["TaskHandler"]
    J -->|valid: knowledge| M["KnowledgeHandler"]
    J -->|valid: chitchat| N["ChitChatHandler"]
    H -->|object| O["解析对象 → 补槽/澄清"]
    O --> L
    L --> P["CommandProcessor 应用命令"]
    P --> Q["FlowExecutor 推进流程"]
    Q --> R["ActionRunner 执行 Action"]
    K --> S["聚合 BotMessage"]
    M --> S
    N --> S
    R --> S
    S --> T["commit_pending_turn"]
    T --> U["Repository.save_state"]
    U --> V["返回 ChatResponse"]
```

**关键点**：所有生成的消息先写入 `pending_turn`，只有整轮成功处理后才 `commit` 进会话历史；若中途异常，则该轮被丢弃，不会污染历史。

---

## 核心概念

### 对话状态 `DialogueState`（聚合根）

按 `sender_id` 组织，是持久化的基本单元，包含：

- `sessions` / `current_session_id`：历史会话与当前会话（`Session` 下挂多轮 `Turn`）。
- `active_task`：当前活跃业务任务（`TaskContext`：`flow_id` + `step_id` + `slots`）。
- `paused_tasks`：被中断挂起的任务栈。
- `active_system_task`：当前系统流程（过场白），其优先级高于业务任务。
- `focused_object`：用户当前聚焦的订单/商品。
- `pending_turn`：正在处理中的轮次（未提交前不进入历史）。

### 三轨道（Track）

| 轨道 | 触发场景 | 处理者 |
| --- | --- | --- |
| `task` | 办理业务（查订单/物流、退款、推荐） | `TaskHandler`（流程引擎） |
| `knowledge` | 咨询信息（商品/订单信息、政策规则） | `KnowledgeHandler`（Provider 检索 + LLM 生成） |
| `chitchat` | 寒暄闲聊 | `ChitChatHandler`（LLM 直接回复） |

`TurnPlanValidator` 强制**一次只命中一个轨道**，多命中或未命中都会触发澄清。

### 流程与步骤（Flow / Step）

业务流程定义在 `flow_config/*.yml`，步骤类型：

- `start`：入口
- `action`：调用一个 Action（如查中台、生成回复）
- `collect`：向用户询问并等待某个槽位，填过则跳过
- `end`：结束

跳转边（`next`）支持：静态边（字符串）、条件边（`if/then`）、兜底边（`else`）。

### 命令（Command）

LLM 输出的 `task.commands` 经 `TurnPlanValidator` 校验后由 `CommandProcessor` 应用：

| 命令 | 作用 |
| --- | --- |
| `start_flow` | 开启业务任务（自动处理中断 / 恢复 / 过场白） |
| `set_slots` | 填充槽位 |
| `cancel_flow` | 取消当前任务 |
| `resume_flow` | 恢复挂起任务（可指定流程，否则恢复最近一个） |

### 系统流程（过场白）

内置于 `system_flows.yml`，用于在业务任务状态切换时插播自然语言提示：

`system_task_started`、`system_task_interrupted`、`system_task_resumed`、`system_task_canceled`、`system_collect_information`。

### Action

| 类型 | Action | 说明 |
| --- | --- | --- |
| 内置 | `action_listen` | 哨兵，表示"等待用户输入"，不产生回复 |
| 内置 | `action_response` | 生成回复，支持 `static`（模板渲染）/ `rephrase`（LLM 改写）/ `generate`（LLM 生成） |
| 自定义 | `action_lookup_order_status` | 查订单状态 |
| 自定义 | `action_lookup_logistics` | 查物流 |
| 自定义 | `action_refund_request` | 提交退款申请 |
| 自定义 | `action_recommend_similar_products` | 相似商品推荐（占位） |

### 知识意图（Knowledge Intent）

`knowledge/intents.py` 预置意图：`product_info`、`order_info`、`refund_policy`、`return_policy`、`shipping_policy`、`platform_rule`、`general_ecommerce_info`，每个意图映射到一个或多个 Provider：

- `api.product` / `api.order`：调用中台 API
- `faq.default` / `rag.default`：FAQ / RAG（当前为占位实现）

---

## 项目结构

```
customer-service-backend/
├── .env / .env.example          # 环境变量（示例可提交，.env 勿提交）
├── pyproject.toml               # 依赖与项目元信息
├── uv.lock                      # uv 锁文件
├── flow_config/                 # 业务流程 YAML 配置
│   ├── user_flows.yml           # 业务流程（订单/物流/退款/推荐）
│   └── system_flows.yml         # 系统过场白流程
└── yxm/                         # 源码根包
    ├── main.py                  # 启动入口（uvicorn.run）
    ├── api/
    │   ├── routers/
    │   │   ├── app.py           # FastAPI app + lifespan
    │   │   ├── chat_router.py   # /api/chat、/api/chat/history
    │   │   └── dependencies.py  # 依赖注入（session/repository/service/engine）
    │   └── schemas.py           # HTTP 请求/响应模型
    ├── service/
    │   └── dialogue_service.py  # 业务服务：加载→处理→保存
    ├── engine/
    │   ├── dialogue_engine.py   # 对话引擎核心（三轨道分发）
    │   └── builder.py           # 引擎组装（流程加载、各类 Handler 装配）
    ├── domain/
    │   ├── state.py             # DialogueState / Session / Turn 聚合根
    │   ├── messages.py          # UserMessage / BotMessage / ProcessResult
    │   └── contexts.py          # TaskContext / 系统流程上下文（带判别器）
    ├── plan/
    │   ├── models.py            # TurnPlan / ClarifyReason 等
    │   ├── turn_planner.py      # LLM 意图路由
    │   └── turn_validator.py    # 防幻觉校验
    ├── task/
    │   ├── handler.py           # TaskHandler：命令 + 流程执行
    │   ├── command/             # 命令模型与处理器
    │   ├── flow/                # 流程模型 / 加载 / 执行 / 跳转边
    │   └── action/              # 动作抽象、注册、内置与自定义动作
    ├── knowledge/               # 知识意图、Provider、注册表、Handler、Responder
    ├── chitchat/                # 闲聊 Handler / Responder
    ├── clarify/                 # 澄清 Responder
    ├── prompts/
    │   ├── loader.py            # 读取 jinja2 模板
    │   ├── history_builder.py   # 历史对话序列化
    │   └── jinja2/              # turn_plan / knowledge / clarify / chitchat 模板
    ├── repository/
    │   └── dialogue_state_repository.py  # 对话状态读写（Upsert）
    ├── models/                  # ORM 模型（dialogue_states 表）
    ├── infrastructure/          # llm / database / http_client / shared(中台调用)
    └── conf/config.py           # pydantic-settings 配置加载
```

---

## 快速开始

### 1. 环境要求

- Python **3.12+**
- MySQL 8.x
- 一个 OpenAI 兼容的 LLM 服务（默认阿里云通义千问 DashScope）
- 一个可访问的电商中台 HTTP 服务（提供订单/物流/商品/退款接口）

### 2. 安装依赖（使用 uv）

```bash
uv sync
```

或使用 pip：

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e .
```

### 3. 配置环境变量

复制 `.env.example` 为 `.env` 并填写：

```bash
cp .env.example .env
```

### 4. 初始化数据库

创建库与表（本仓库未使用迁移工具，表结构由 `yxm/models` 中的 ORM 模型派生）：

```sql
CREATE DATABASE IF NOT EXISTS customer_service
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE customer_service;

CREATE TABLE IF NOT EXISTS dialogue_states (
  sender_id  VARCHAR(255) NOT NULL PRIMARY KEY,
  state_json TEXT         NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

> 请确保 `DATABASE_URL` 中的库名、账号、密码与实际一致。

### 5. 启动服务

```bash
# 方式一：使用启动入口（读取 .env 中的 APP_HOST / APP_PORT）
uv run python -m yxm.main

# 方式二：直接使用 uvicorn
uv run uvicorn yxm.api.routers.app:app --host 127.0.0.1 --port 18082
```

启动后会初始化数据库引擎、HTTP 客户端连接池与对话引擎（加载 `flow_config/*.yml`），随后监听 `APP_PORT`（默认 `18082`）。

### 6. 访问文档

- Swagger UI：`http://127.0.0.1:18082/docs`
- OpenAPI：`http://127.0.0.1:18082/openapi.json`

---

## 配置说明

配置由 `yxm/conf/config.py`（pydantic-settings）从项目根目录 `.env` 读取：

| 变量 | 必填 | 说明 | 示例 |
| --- | --- | --- | --- |
| `LLM_MODEL` | ✅ | 模型名称 | `qwen-plus` |
| `LLM_BASE_URL` | ✅ | OpenAI 兼容接口地址 | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `LLM_API_KEY` | ✅ | LLM API Key | `sk-...` |
| `COMMERCE_API_BASE_URL` | ✅ | 电商中台服务地址 | `http://127.0.0.1:18081` |
| `DATABASE_URL` | ✅ | 异步数据库连接串 | `mysql+asyncmy://root:123456@127.0.0.1:3306/customer_service?charset=utf8mb4` |
| `DATABASE_URL_SYNC` | ✅ | 同步数据库连接串（配置项，当前代码未实际使用） | `mysql+pymysql://root:123456@127.0.0.1:3306/customer_service?charset=utf8mb4` |
| `APP_HOST` | ✅ | 服务监听地址 | `127.0.0.1` |
| `APP_PORT` | ✅ | 服务监听端口 | `18082` |

> ⚠️ `.env` 含密钥，请勿提交到版本库；仅供示例的 `.env.example` 可提交。

---

## HTTP API

### `POST /api/chat` — 发送消息

**请求体 `ChatRequest`**：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `sender_id` | string | ✅ | 用户唯一标识 |
| `message_id` | string | ❌ | 客户端消息 ID；不传则由服务端生成 UUID |
| `text` | string | ❌ | 文本消息（`text`、`object` 至少传一个） |
| `object` | object | ❌ | 聚焦对象消息（点击卡片） |

`object` 结构（`ChatObject`）：`{ "type": "order"|"product", "id": "...", "title": "...", "attributes": {} }`

**请求示例（文本）**：

```bash
curl -X POST http://127.0.0.1:18082/api/chat \
  -H "Content-Type: application/json" \
  -d '{"sender_id":"u1001","text":"帮我查一下订单状态"}'
```

**请求示例（点击订单卡片）**：

```bash
curl -X POST http://127.0.0.1:18082/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "sender_id":"u1001",
    "object":{"type":"order","id":"A-2026/04/08-002","title":"订单","attributes":{}}
  }'
```

**响应体 `ChatResponse`**：

```json
{
  "sender_id": "u1001",
  "message_id": "生成的或回显的消息ID",
  "messages": [
    { "text": "好的，我们先处理订单状态查询。" },
    { "text": "请告诉我你的订单号。" }
  ]
}
```

`messages` 为机器人回复列表，可能包含多条（如"过场白 + 提问"）。

### `GET /api/chat/history` — 查询历史

| 参数 | 位置 | 说明 |
| --- | --- | --- |
| `sender_id` | query | 用户唯一标识 |

返回该用户所有会话下的消息（按轮次展开，用户消息在前、机器人消息依次在后）：

```json
{
  "sender_id": "u1001",
  "messages": [
    { "session_id": "...", "role": "user", "text": "帮我查订单状态", "object": null },
    { "session_id": "...", "role": "bot",  "text": "请告诉我你的订单号。", "object": null }
  ]
}
```

---

## 流程（Flow）配置指南

业务与系统流程均为 YAML，由 `FlowLoader` 加载并做多态反序列化。文件分为 `slots` 与 `flows` 两部分。

```yaml
slots:
  order_number:
    type: text
    label: 订单号
    description: 用户的订单号

flows:
  order_status_query:
    name: 订单状态查询
    description: 帮用户查询订单当前的处理状态。   # 会提供给 LLM 做路由判断
    steps:
      - id: start
        type: start
        next: ask_order_number

      - id: ask_order_number
        type: collect
        slot_name: order_number
        response:
          text: "请告诉我你的订单号。"
        next: lookup_order_status

      - id: lookup_order_status
        type: action
        action: action_lookup_order_status
        next: show_order_status

      - id: show_order_status
        type: action
        action: action_response
        args:
          text: "订单{{ slots.order_number }}当前状态是：{{ slots.order_status }}。{{ slots.order_summary }}"
        next: end

      - id: end
        type: end
        next: []
```

要点：

- 每个 `flow` 必须有且仅有一个 `start` 步骤，`start_step()` 会据此推导入口。
- `start` 的 `next` 可写条件边，实现分支：
  ```yaml
  next:
    - if: "slots.get('product_id')"
      then: recommend_similar_products
    - else: ask_product_id
  ```
- `action_response` 的 `args.text` 使用 Jinja2 渲染，可访问 `slots` 与 `context`（当前任务/系统上下文）。
- `mode: rephrase` 时可用 `prompt` 让 LLM 对模板话术做自然化改写。
- `collect` 步骤会自动尝试用 `focused_object` 补槽（`order`→`order_number`，`product`→`product_id`），补到则跳过提问。

> 新增流程只需在 `user_flows.yml` 增加定义、在 `slots` 中声明所需槽位，并确保对应 Action 已注册即可，无需修改引擎。

---

## 扩展指南

### 新增一个自定义 Action

在 `yxm/task/action/custom/` 下新建模块，继承 `Action` 并设置唯一 `name`：

```python
# yxm/task/action/custom/check_coupon.py
from typing import Any
from yxm.domain.state import DialogueState
from yxm.task.action.base import Action, ActionResult

class CheckCouponAction(Action):
    name = "action_check_coupon"

    async def run(self, state: DialogueState, action_kwargs: dict[str, Any]) -> ActionResult:
        # 从 state.active_task.slots 取入参，返回 slot_updates / messages
        return ActionResult(slot_updates={"coupon_ok": True})
```

`build_action_runner()` 会**自动扫描** `custom` 包并注册其中的 `Action` 子类，无需手动登记。随后在 YAML 中通过 `action: action_check_coupon` 引用即可。

### 新增一个知识意图 / Provider

1. 在 `yxm/knowledge/intents.py` 的 `KNOWLEDGE_INTENTS` 中登记意图，绑定 `provider_ids`。
2. 如需新数据源，在 `yxm/knowledge/providers.py` 实现 `KnowledgeProvider` 子类（实现 `retrieve(state) -> list[KnowledgeChunk]`），并在 `yxm/engine/builder.py` 的 `provider_registry` 中注册。

### 新增/调整提示词

修改 `yxm/prompts/jinja2/*.jinja2` 即可（`turn_plan`、`knowledge_respond`、`clarify_respond`、`chitchat_respond`），由 `load_prompt` 按文件名加载。

---

## 外部中台接口契约

`infrastructure/shared.py` 封装了对电商中台（`COMMERCE_API_BASE_URL`）的调用，约定响应为 `{ "data": {...} }` 结构：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/orders/{order_id}` | 查询订单信息 |
| `GET` | `/orders/{order_id}/logistics` | 查询物流信息 |
| `GET` | `/products/{product_id}` | 查询商品信息 |
| `POST` | `/orders/{order_id}/refund-applications` | 提交退款申请 |

退款请求体：`{ "submitted_by": "...", "reason": "..." }`。接口异常时返回 `None` / `{"success": false, ...}`，由上层 Action 兜底为用户友好提示。

---

## 现状与后续规划

当前已实现的完整链路：文本/对象消息 → 三轨道路由与校验 → 流程引擎 / 知识检索 / 闲聊 → 澄清 → 状态持久化。

已知的占位与待完善项：

- `FAQProvider`（`faq.default`）尚未接入 MySQL，返回固定占位内容。
- `RAGProvider`（`rag.default`）尚未接入向量库（如 Milvus）。
- `action_recommend_similar_products` 为推荐能力占位，尚未接入搜索/推荐系统。
- 数据库表未使用迁移工具（Alembic），需手动建表。
- `register_custom_actions` 已支持自动扫描，知识 Provider 仍为手动装配（见 `builder.py` 中 `TODO`）。

---

<p align="center">电商小二 · 让智能客服的每一次对话，都落在正确的流程里。</p>
