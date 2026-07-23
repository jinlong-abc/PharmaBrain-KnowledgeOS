# PharmaBrain KnowledgeOS — App 层设计文档

> 状态：设计中
> 最后更新：2026-03-28

---

## 一、目标

在已构建的知识图谱（Neo4j）和向量库（Qdrant）之上，提供：

1. **自然语言查询接口** — 用户用中文/英文提问，系统返回结构化+自然语言混合的答案
2. **结果导出** — 将查询结果导出为 CSV / Excel / JSON
3. **对外 API** — FastAPI HTTP 接口，供前端或其他系统调用

---

## 二、数据资产概览

### Neo4j 知识图谱

| 节点类型      | 数量      | 说明                                |
|---------------|-----------|-------------------------------------|
| Compound      | 2,409,258 | 化合物（ChEMBL + DrugBank + PubChem） |
| Variant       | 1,206,078 | 基因变异（ClinVar + GWAS）            |
| ClinicalTrial | 439,658   | 临床试验                            |
| PDBEntry      | 250,359   | 蛋白质结构                          |
| Disease       | 129,253   | 疾病（EFO + MONDO + MeSH + HP）       |
| Gene          | 50,864    | 基因                                |
| GOTerm        | 38,739    | GO 功能分类                         |
| Protein       | 36,567    | 蛋白质（UniProt）                     |
| Antibody      | 11,699    | 抗体                                |
| SideEffect    | 4,251     | 药物副作用                          |
| Pathway       | 2,437     | 通路（KEGG + Reactome）               |
| ADC           | 115       | 抗体偶联药物                        |

**关系类型（20种）：**
TARGETS, HAS_INDICATION, CAUSES, ASSOCIATED_WITH, IS_A, PARTICIPATES_IN,
ANNOTATED_WITH, LOCATED_IN, INTERACTS_WITH, HAS_SIDE_EFFECT, STUDIES,
TESTED_IN, DEGRADES, METABOLIZED_BY, TRANSPORTED_BY, ENCODES,
HAS_STRUCTURE, HAS_EC, HAS_DEPENDENCY, USES_GERMLINE

### Qdrant 向量库（10个集合，bge-m3 1024维）

| 集合            | 条数    | 内容             |
|-----------------|---------|------------------|
| proteins        | 36,567  | 蛋白质语义描述   |
| compounds       | 42,387  | 化合物描述       |
| diseases        | 129,253 | 疾病描述         |
| go_terms        | 38,739  | GO 功能描述      |
| pathways        | 2,437   | 通路描述         |
| side_effects    | 4,251   | 副作用描述       |
| antibodies      | 11,699  | 抗体描述         |
| clinical_trials | 439,658 | 临床试验描述     |
| variants        | ~40,000 | 变异描述（索引中） |
| adcs            | 115     | ADC 描述         |

---

## 三、整体架构

```
用户输入（自然语言）
        │
        ▼
┌──────────────────┐
│   QueryRouter    │  判断问题类型，选择检索策略
└────────┬─────────┘
         │
    ┌────┴────┐
    │         │
    ▼         ▼
[串联策略]  [并联策略]        ← 见第四节
    │         │
    └────┬────┘
         ▼
┌──────────────────┐
│  ContextBuilder  │  整合检索结果，构建 LLM 上下文
└────────┬─────────┘
         ▼
┌──────────────────┐
│   LLM（生成）    │  生成自然语言回答
└────────┬─────────┘
         ▼
┌──────────────────┐
│  ResultFormatter │  结构化输出 + 来源标注
└────────┬─────────┘
         ▼
   回答 / 导出文件
```

---

## 四、检索策略

### 策略 A：串联（语义找节点 → 图遍历）

适用于：**单实体展开型问题**

```
"EGFR 靶点有哪些药物？"

① 向量检索 proteins 集合 → 找到 Protein(P00533, EGFR)
② 图遍历：
   (Protein:EGFR)<-[:TARGETS]-(Compound|ADC|Antibody)
                              -[:HAS_INDICATION]->(Disease)
③ LLM 整合回答
```

**优势：** 实现简单、结果可靠、无幻觉风险
**劣势：** 图遍历路径需预设，多条件查询困难

### 策略 B：并联（LLM 生成 Cypher + 向量检索同时跑）

适用于：**多条件精确查询**

```
"II期临床、靶向HER2、适应症是乳腺癌的ADC有哪些？"

├─ 向量检索：语义兜底（找 HER2、乳腺癌相关节点）
└─ LLM 读 Schema → 生成 Cypher → Neo4j 执行
        ↓ 失败则降级到向量结果
两路结果合并 → LLM 整合回答
```

**优势：** 能处理复杂多条件查询，表达能力强
**劣势：** Cypher 生成可能出错，需要验证+重试机制，幻觉风险高

### 策略 C：文档引导模板查询（Agent + Query Library）

适用于：**有明确业务意图、需要可靠执行的查询**

```
"HER2阳性乳腺癌有哪些在研ADC，分别处于几期？"

① LLM 读"目录文档"（schema 概览，轻量）
  → 识别涉及节点：ADC、Disease、ClinicalTrial
  → 选定章节："ADC查询模板"、"临床试验过滤模板"

② LLM 读选定章节的详细文档
  → 获取预定义 Cypher 模板 + 参数说明
  → 提取参数：target="HER2", disease="乳腺癌"

③ 填参执行（不生成 Cypher，填模板）
  MATCH (a:ADC)-[:TARGETS]->(p:Protein {gene_name: $target})
  MATCH (a)-[:HAS_INDICATION]->(d:Disease)
  WHERE d.name CONTAINS $disease
  OPTIONAL MATCH (ct:ClinicalTrial)-[:STUDIES]->(a)
  RETURN a, d, ct.phase

④ 结果 → LLM 整合回答
```

**优势：** 可靠性高（模板预验证）、可扩展（加文档章节即可）、幻觉风险低
**劣势：** 需维护查询库文档；完全超出模板范围的问题需降级兜底

### 三种策略对比

|                | 策略 A（串联） | 策略 B（NL2Cypher） | 策略 C（文档引导模板） |
|----------------|--------------|-------------------|----------------------|
| 实现复杂度     | 低           | 高                | 中                   |
| 查询可靠性     | 高           | 低                | 高                   |
| 多条件查询能力 | 弱           | 强                | 中                   |
| 延迟           | 低           | 中                | 中（多次LLM调用）      |
| 幻觉风险       | 无           | 高                | 低                   |
| 扩展方式       | 改代码       | 不需要            | 写文档               |
| 超出范围时     | 结果残缺     | Cypher报错        | 降级兜底             |

### 策略选择模式

用户可以在每次查询时**显式指定策略**，也可以使用默认的自动路由。

```python
# API 调用示例
POST /query
{
  "question": "HER2阳性乳腺癌有哪些在研ADC？",
  "strategy": "auto"   # 可选值见下表
}
```

| `strategy` 值 | 含义                                                |
|---------------|-----------------------------------------------------|
| `"auto"`      | 默认：系统自动路由，C → A → B 三层降级                |
| `"template"`  | 强制策略 C：仅用文档引导模板，无模板则返回"无结果"    |
| `"graph"`     | 强制策略 A：仅用向量+图遍历                          |
| `"cypher"`    | 强制策略 B：LLM 直接生成 Cypher，适合熟悉图结构的用户 |
| `"vector"`    | 纯向量检索 + LLM，不走图，适合开放性问题              |

**使用场景举例：**
- 研究人员熟悉数据结构 → 选 `cypher`，直接表达精确查询意图
- 不确定数据里有没有 → 选 `auto`，系统自动尝试
- 想要稳定可复现的结果 → 选 `template`，只走经过验证的模板
- 问开放性综述问题 → 选 `vector`

### 默认自动路由规则（strategy=auto）

```
用户查询
    │
    ▼
策略 C：文档引导模板查询
    │ 无匹配模板
    ▼
策略 A：串联（语义找节点 → 图展开）
    │ 仍不满足
    ▼
策略 B：NL2Cypher + 向量并行兜底
    ▼
LLM 整合 → 回答
```

| 问题特征                         | 自动路由到   |
|----------------------------------|--------------|
| 有对应查询模板                   | 策略 C       |
| 单实体展开（"有哪些相关…"）        | 策略 A       |
| 开放性问题（"解释"、"总结"、"分析"） | 纯向量 + LLM |
| 复杂多条件 / 统计 / 无模板匹配   | 策略 B       |

---

## 五、模块设计

### 5.1 `app/retriever/`

```
retriever/
├── vector.py     # Qdrant 语义检索
│   └── VectorRetriever.search(query, collections, top_k)
├── graph.py      # Neo4j 图遍历（策略A预设路径）
│   └── GraphRetriever.expand(node_id, node_type, depth)
└── cypher.py     # LLM 生成 Cypher 并执行（策略B）
    └── CypherRetriever.query(nl_query, schema)
```

### 5.2 `app/engine/`

```
engine/
├── router.py     # QueryRouter：判断问题类型
├── context.py    # ContextBuilder：整合多路检索结果
└── engine.py     # QueryEngine：主入口，串联所有组件
```

### 5.3 `app/export/`

```
export/
├── formatter.py  # 结果格式化（JSON / 表格）
└── exporter.py   # 导出 CSV / Excel
```

### 5.4 `app/api/`

```
api/
├── main.py       # FastAPI app
└── routes/
    ├── query.py  # POST /query
    └── export.py # POST /export
```

---

## 六、LLM 支持

支持四个主流提供商，通过配置切换，代码层统一接口。

### 支持的提供商

| 提供商            | 模型推荐                          | API Base               |
|-------------------|-----------------------------------|------------------------|
| DeepSeek          | deepseek-chat / deepseek-reasoner | api.deepseek.com       |
| Qwen（阿里云）      | qwen-max / qwen-plus              | dashscope.aliyuncs.com |
| Claude（Anthropic） | claude-sonnet-4-6                 | api.anthropic.com      |
| ChatGPT（OpenAI）   | gpt-4o / gpt-4o-mini              | api.openai.com         |

### 配置方式

```yaml
# app/config.yaml
llm:
  default_provider: deepseek   # 默认使用
  providers:
    deepseek:
      api_key: ${DEEPSEEK_API_KEY}
      model: deepseek-chat
    qwen:
      api_key: ${QWEN_API_KEY}
      model: qwen-max
    claude:
      api_key: ${ANTHROPIC_API_KEY}
      model: claude-sonnet-4-6
    openai:
      api_key: ${OPENAI_API_KEY}
      model: gpt-4o
```

用户查询时也可指定：

```python
POST /query
{
  "question": "...",
  "strategy": "auto",
  "llm": "claude"     # 不填则用 default_provider
}
```

### 代码层抽象

```python
# app/llm/base.py
class BaseLLMProvider:
    async def chat(self, messages: list[dict]) -> str: ...

# 四个具体实现继承此基类
# app/llm/deepseek.py / qwen.py / claude.py / openai.py
```

---

## 七、查询库（Query Library）初版范围

查询库是策略C的核心，设计为**文档文件夹**，LLM 通过读文档来选模板、填参数。

### 初版覆盖 5 个场景（够用原则）

```
app/query_library/
├── 00_index.md          ← 目录（LLM第一步读，列出所有模板的一句话描述）
├── 01_drug_target.md    ← 药物-靶点查询（最核心）
├── 02_disease_drug.md   ← 疾病-药物查询
├── 03_adc.md            ← ADC 专项（靶点/适应症/临床期）
├── 04_clinical_trial.md ← 临床试验查询（期数/状态/适应症）
└── 05_protein_info.md   ← 蛋白信息查询（功能/通路/结构）
```

每个文件结构示例（`03_adc.md`）：

```markdown
## ADC 查询模板

### 模板 ADC-1：按靶点查 ADC
**触发条件**：用户问某个靶点有哪些 ADC
**参数**：target_gene（基因名，如 HER2、EGFR）
**Cypher**：
MATCH (a:ADC)-[:TARGETS]->(p:Protein)
WHERE p.gene_name = $target_gene
OPTIONAL MATCH (a)-[:HAS_INDICATION]->(d:Disease)
RETURN a.name, a.phase, collect(d.name) AS indications

### 模板 ADC-2：按适应症查 ADC + 临床期
**触发条件**：用户问某疾病有哪些在研 ADC
**参数**：disease_keyword（疾病关键词）
...
```

### 扩展机制

后续根据用户实际查询记录，发现高频未命中的问题类型，直接**新增 `.md` 文件**即可，不需要改代码。系统每次启动时自动扫描 `query_library/` 文件夹加载所有模板。

---

## 八、前端界面

### 技术选型：Gradio

用 **Gradio** 构建 Web UI，原因：
- 纯 Python，和现有代码栈一致，无需前端开发
- 内置聊天界面、按钮组、文件下载，功能刚好够用
- 部署简单，局域网内同事直接浏览器访问
- 后续若需要更复杂界面，可无缝换成 FastAPI + React

### 界面布局

```
┌─────────────────────────────────────────────────────┐
│  PharmaBrain KnowledgeOS                            │
├──────────────┬──────────────────────────────────────┤
│              │                                      │
│  ⚙ 设置面板  │         对话区域                     │
│              │                                      │
│  LLM选择：   │  [用户] HER2靶点有哪些ADC？           │
│  ○ DeepSeek  │                                      │
│  ○ Qwen      │  [系统] 找到以下5个ADC药物：          │
│  ○ Claude    │  · T-DM1 (Kadcyla) - 已上市          │
│  ○ ChatGPT   │  · T-DXd (Enhertu) - 已上市          │
│              │  · ...                               │
│  查询策略：  │                                      │
│  ○ 自动      │  来源：Neo4j图遍历 + 模板ADC-1        │
│  ○ 模板      │                                      │
│  ○ 图遍历    ├──────────────────────────────────────┤
│  ○ Cypher    │  📥 导出：格式[CSV ▾]  [下载]         │
│  ○ 向量      │  （CSV/Excel/JSON/Word/MD 选一种）    │
│              │                                      │
│              │  [输入框................] [发送]      │
└──────────────┴──────────────────────────────────────┘
```

### 交互细节
- **LLM 选择**：Radio 按钮，实时切换
- **策略选择**：Radio 按钮，默认"自动"
- **导出按钮**：点击后直接下载对应格式文件
- **来源标注**：每条回答下方显示数据来源（用了哪条模板/哪个集合）
- **多轮对话**：保留上下文，支持追问

---

## 九、导出格式

用户从下拉菜单选择一种格式后点"下载"，内容相同，格式不同：

| 格式         | 用途                  | 实现        |
|--------------|-----------------------|-------------|
| CSV          | 数据处理、导入其他工具 | pandas      |
| Excel        | 报告、共享给非技术人员 | openpyxl    |
| JSON         | 程序化处理、API对接    | 内置        |
| Word (.docx) | 正式报告、文档存档     | python-docx |
| Markdown     | 笔记、GitHub、Notion    | 字符串模板  |

导出内容包含：
- 查询问题
- 结构化结果表格（节点列表、关系）
- LLM 生成的自然语言摘要
- 数据来源标注
- 查询时间戳

---

## 十、部署方式

```
服务器（10.3.7.232）
├── Neo4j Docker容器      :7474 / :7687
├── Qdrant Docker容器     :6333
├── FastAPI 后端          :8000   ← app/api/
└── Gradio 前端           :7860   ← app/ui/

同事访问：http://10.3.7.232:7860
```

内网直接访问，暂不加认证（内部使用）。后续若需要可加简单的用户名密码。

---

## 十一、用户管理

### 功能概述

| 功能       | 说明                                           |
|------------|------------------------------------------------|
| 邀请码注册 | 管理员生成邀请码，用户凭码注册                  |
| 用户登录   | 用户名 + 密码                                  |
| 查询日志   | 每次查询记录：用户、问题、策略、LLM、token消耗、时间 |
| 管理后台   | 查看所有用户、查询历史、token统计                |

### 数据库（SQLite）

```
app/db/pharma.db
├── users          用户表
│   ├── id, username, password_hash
│   ├── invite_code（注册时使用的邀请码）
│   ├── is_admin（是否管理员）
│   └── created_at
│
├── invite_codes   邀请码表
│   ├── code, created_by, used_by, used_at
│   └── is_used
│
└── query_logs     查询日志表
    ├── id, user_id, question, strategy, llm_provider
    ├── tokens_in, tokens_out（输入/输出token数）
    ├── duration_ms（查询耗时）
    ├── result_count（返回结果条数）
    └── created_at
```

### 界面扩展

**登录/注册页**（首次进入显示）：
- 登录：用户名 + 密码
- 注册：用户名 + 密码 + 邀请码

**普通用户**：主界面增加"我的查询历史"Tab

**管理员**：额外显示"管理后台"Tab
- 用户列表 + 邀请码生成
- 各用户 token 消耗统计表
- 全量查询日志

---

## 十二、完整目录结构

```
app/
├── DESIGN.md
├── config.yaml              # LLM密钥、Neo4j/Qdrant连接配置
├── llm/                     # LLM提供商抽象
│   ├── base.py
│   ├── deepseek.py
│   ├── qwen.py
│   ├── claude.py
│   └── openai.py
├── retriever/               # 检索模块
│   ├── vector.py            # Qdrant语义检索
│   ├── graph.py             # Neo4j图遍历（策略A）
│   └── cypher.py            # LLM生成Cypher（策略B）
├── engine/                  # 查询引擎
│   ├── router.py            # 策略路由
│   ├── template.py          # 模板加载与匹配（策略C）
│   ├── context.py           # 多路结果整合
│   └── engine.py            # 主入口
├── query_library/           # 查询模板文档（策略C）
│   ├── 00_index.md
│   ├── 01_drug_target.md
│   ├── 02_disease_drug.md
│   ├── 03_adc.md
│   ├── 04_clinical_trial.md
│   └── 05_protein_info.md
├── export/                  # 结果导出
│   ├── formatter.py         # 结果格式化
│   └── exporter.py          # CSV/Excel/JSON/Word/MD导出
└── ui/                      # Gradio前端
    └── app.py
```

---

## 七、目录结构

```
奖章架构尝试/
├── gold/               # 数据构建层（已完成）
│   ├── kg/             # Neo4j CSV 导出
│   └── vector/         # Qdrant 向量索引
├── app/                # 查询服务层（本文档）
│   ├── retriever/      # 检索模块
│   ├── engine/         # 查询引擎
│   ├── export/         # 结果导出
│   ├── api/            # HTTP 接口
│   └── DESIGN.md       # 本文档
└── data/               # 存储层
    ├── neo4j/
    └── qdrant/
```
