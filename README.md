# 餐饮企业知识中枢 V1.0

**面向连锁餐饮、宴会、酒店与食品业务的独立 AI 知识工程求职作品。以同庆楼公开招聘场景为设计参考，不是同庆楼官方系统、真实内部数据或上线项目。**

## 设计背景

同庆楼 2025 年报披露，其餐饮、宾馆、食品三类业务协同经营，报告期末共有 135 家直营门店；公司已经建设 ERP、WMS/TMS、HR、成本管控、OA、BI 等系统，并自研酒店预订、CRM 等业务系统。因此本作品不是替代其 ERP，而是验证如何在已有系统上构建统一语义层、知识图谱及可解释智能应用。公开信息来源：[同庆楼2025年年度报告，第27页](https://static.cninfo.com.cn/finalpage/2026-04-23/1225157652.PDF#page=27)；真实系统接口、内部数据及制度未知。

## 快速运行（Windows）

1. 下载仓库 ZIP，解压后打开项目目录。
2. 已安装 Python 3.11 或 3.12 时，双击 `start_windows.bat`。首次安装依赖需要可访问 PyPI。
3. 浏览器打开 http://127.0.0.1:8000 ，即可进入工作台。
4. 默认不需要 API Key，不需要 GPU，不连接真实企业系统。默认仅绑定本机。

PowerShell：
```powershell
cd .\restaurant-knowledge-hub
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```
开发接口文档：http://127.0.0.1:8000/docs

## 8 个工作台模块

| 模块 | 实现 |
|---|---|
| 经营总览 | 经营单元及统计周期过滤、销售曲线、估算食材毛利、宴会预约、营销归因指标 |
| 异常预警 | 采购价格、菜品毛利、宴会备料、临期库存和设备温度五类规则；证据追踪、人工复核 |
| 智能分析 Agent | 有界问题路由、数据查询、知识关系、确定性规则、报告输出；可选 Ollama 建议 |
| 领域本体 | 15 个业务类、16 类对象关系、5 条规则；OWL/RDFS Turtle 导出 |
| 文档知识库 | 4 份模拟 SOP，字符双字 TF-IDF 检索，返回段落和文档来源，映射至规则 |
| 知识图谱 | 538 实体、1131 关系（初始数据，导入后动态变化），节点探索、属性、RDF 图导出 |
| 数据融合 | 6 类源 CSV 模板及字段映射，门店跨源主数据编码、校验、幂等、冲突回滚 |
| 操作日志 | SQLite 持久化模拟数据导入及风险复核记录 |

## 岗位要求对照

| 招聘职责 | 对应作品 |
|---|---|
| 本体设计与建设 | Store、Dish、Recipe、Ingredient、Supplier、Sale、Purchase、Stock、Banquet、Device、Reading、Campaign、Policy、Rule、Risk |
| 知识图谱、实体关系建模、知识融合与语义推理 | 统一门店与商品编码；关系类型验证；结构化事实与 SOP 规则关联；规则产生异常实体与证据边 |
| ERP、CRM、营销、IoT 等数据映射 | POS/ERP/WMS/CRM/IoT/营销六类模拟数据，字段映射、主数据交叉表、导入；文本检索与制度规则映射 |
| AI Agent、指标分析及生产优化 | 固定五步可解释工具流程、近7日毛利预警、未来7日宴会备料计算、价格异常及冷链复核 |
| 业务咨询及实施 | 需求假设、数据字典、算式、演示脚本、验收与生产化路线见 docs |

## 数据与可复核结果

全部 499 条初始业务记录为合成数据，模拟基准日固定 2026-12-24，包含 4 个虚构经营单元。初始计算：
- 近30日模拟净销售额 ¥768,873.60；估算食材毛利率 69.72%（不是财务净利）。
- 南京示范宴会中心：近期牛肉采购单价 ¥90/kg，对历史单笔均价 ¥62.93/kg 上涨约43.02%；宴会牛肉近7日估算食材毛利率18.53%。
- 已确认宴会32桌、320份宴会牛肉 × 0.45kg = 144kg 原料需求；未过期在手12kg，缺口132kg。取消预订不计。
- 另外两类规则：模拟冷藏设备单次温度超过演示阈值；库存临期。**不用于实际食品安全判定**。
- 所有规则都由程序计算；Agent 不凭空生成指标、不执行采购、支付、控制设备。

## 架构

```mermaid
flowchart LR
 A[POS ERP WMS CRM IoT 营销] --> B[字段映射与主数据统一]
 B --> C[(SQLite 业务事实)]
 D[模拟 SOP 文档] --> E[TF-IDF 检索]
 C --> F[本体与实体关系]
 E --> F
 F --> G[确定性规则推理]
 C --> G
 G --> H[风险与证据]
 H --> I[可解释 Agent / 人工复核]
 E --> I
 I --> J[本地操作日志]
```

严格区分：本体定义业务语义，图谱保存/计算事实关系，规则推理通过 Python 逻辑完成；未使用通用 OWL reasoner 或 Neo4j，RDF 是可导出交换格式。数据存储为 SQLite JSON 记录，图在查询时构建，适合小型原型而非生产规模。

## 可选本地大模型

已安装 Ollama 且有模型时，启动前设置（例如）：
```powershell
$env:RESTAURANT_OLLAMA_MODEL="qwen3:4b"
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Agent 页面勾选本地 Ollama 即可尝试调用 127.0.0.1:11434。无模型/调用失败自动回退离线规则结果；模型建议和确定性结果分离。本次未实测真实 Ollama 调用。用户的 GT730 显卡不必承担训练或推理，基础功能不依赖模型。

## 测试与演示

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```
参见 [自动测试报告](docs/TEST_REPORT.txt)、[面试演示](docs/INTERVIEW_CN.md)、[需求与实施设计](docs/DESIGN_CN.md)。浏览器测试脚本位于 tests/browser_smoke.py（需安装 Playwright 和 Chromium；此次环境缺少可运行浏览器，未宣称界面端到端通过）。

## 生产使用边界

此项目只面向本地模拟求职演示，无真实身份权限、无生产接口、无正式数据治理及安全审计、无真正的资源调度/ERP回写。不要上传真实客户信息，也不要直接部署到公网。上线需补齐 SSO/RBAC、业务授权、数据治理、主数据版本管理、增量同步、源数据质量、指标对账、跨门店隔离、可用性、回测、模型评估、审计和备份等。实际企业阈值必须与业务负责人确认。
