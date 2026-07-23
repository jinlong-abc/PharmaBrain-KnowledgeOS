# PharmaBrain KnowledgeOS 程序说明文档

**多源药学知识图谱与检索约束型大语言模型问答系统**

- 文档版本：V1.0
- 生成日期：2026-07-23
- 项目路径：/home/wjl/data/movable/DATA_code/PharmaBrain/奖章架构尝试
- 短路径：/home/wjl/pharmabrain_medal

---

## 1. 文档概述

本文档为 PharmaBrain KnowledgeOS 程序说明文档，用于说明软件的总体目标、系统架构、运行环境、部署流程、功能模块、使用方法、测试维护和后续扩展方式。文档可作为项目交付、内部培训、软件著作权登记和后续研发维护的基础材料。

PharmaBrain KnowledgeOS 是面向药物发现和转化药学研究的多源药学知识图谱智能问答系统。系统通过 Bronze、Silver、Gold 分层架构整合多源生物医药数据，构建 Neo4j 知识图谱和 Qdrant 向量索引，并提供检索约束型大语言模型问答能力。

| 项目 | 说明 |
|---|---|
| 项目名称 | PharmaBrain KnowledgeOS |
| 文档版本 | V1.0 |
| 生成日期 | 2026-07-23 |
| 项目路径 | /home/wjl/data/movable/DATA_code/PharmaBrain/奖章架构尝试 |
| 短路径 | /home/wjl/pharmabrain_medal |

## 2. 软件定位与应用场景

本软件定位为药学数据整合、知识图谱检索和自然语言问答平台，主要服务于药物发现早期调研、靶点证据梳理、疾病相关药物分析、临床试验检索、ADC 药物分析和实体报告生成等任务。

系统不是通用聊天机器人。其核心特点是将大语言模型约束在数据库检索结果上，使自然语言答案能够追溯到图数据库、向量库、银层数据库和查询模板。

| 项目 | 说明 |
|---|---|
| 靶点调研 | 查询靶点相关药物、疾病、通路、结构和临床证据 |
| 药物调研 | 查询药物靶点、适应症、临床试验和安全性 |
| 疾病调研 | 查询疾病相关靶点、药物、变异和临床试验 |
| ADC 分析 | 查询 ADC 靶点、payload、linker、DAR 和药物状态 |
| 报告生成 | 生成实体档案 Word 报告 |
| 结果导出 | 导出 CSV、Excel、JSON、Markdown、Word 等结果 |

## 3. 系统总体架构

系统采用四层架构。Bronze 层负责原始数据下载和版本化；Silver 层负责解析、清洗和标准化，并保存为 SQLite；Gold 层负责导出 Neo4j 知识图谱和 Qdrant 向量索引；Application 层负责 Web UI、查询引擎、LLM 调用、报告生成、用户管理和反馈记录。

这种架构将数据工程和应用服务分离，有利于数据重建、版本追溯、局部更新和问题排查。

| 项目 | 说明 |
|---|---|
| Bronze 铜层 | 原始文件、下载记录、MD5、版本标签 |
| Silver 银层 | 各数据源 SQLite 数据库和标准化表 |
| Gold 金层 | Neo4j 图谱、Qdrant 向量库、导入 CSV |
| Application 应用层 | Gradio UI、QueryEngine、ReportEngine、用户和反馈模块 |

## 4. 项目目录结构

项目根目录包含数据适配器、核心基类、银层数据库、金层图谱、向量索引、应用层代码和文档材料。各目录职责清晰，便于扩展新的数据源和新的查询能力。

| 项目 | 说明 |
|---|---|
| main.py | 多源数据流水线入口 |
| adapters/ | 各数据源 bronze/silver 适配器 |
| core/ | Bronze/Silver 基类、日志工具 |
| data/silver/ | 银层 SQLite 数据库 |
| gold/kg/ | 知识图谱导出和 Neo4j 导入 |
| gold/vector/ | 向量文本构建和 Qdrant 索引 |
| app/ | Web 应用、查询、LLM、用户管理 |
| app/query_library/ | 模板查询库 |
| 项目文章撰写/gpt/ | 论文、图表和项目文档 |

## 5. 主要技术栈

PharmaBrain 主要使用 Python 开发，结合 SQLite、Neo4j、Qdrant、Gradio、SentenceTransformers 和多种 LLM API。数据层和应用层均采用脚本化、模块化设计。

| 项目 | 说明 |
|---|---|
| Python | 数据处理、服务逻辑和脚本开发 |
| SQLite | 银层数据库和用户管理数据库 |
| Neo4j | 知识图谱存储和 Cypher 查询 |
| Qdrant | 语义向量检索 |
| bge-m3 | 实体文本向量化模型 |
| Gradio | 浏览器交互界面 |
| DeepSeek/Qwen/Claude/OpenAI | 大语言模型服务 |
| python-docx | Word 报告和文档生成 |

## 6. 数据源与实体覆盖

系统整合蛋白、化合物、疾病、遗传变异、通路、结构、临床试验、抗体、ADC、抗菌肽、降解剂和安全性等多类数据。不同来源的数据经过银层规范化后进入金层图谱和向量库。

| 项目 | 说明 |
|---|---|
| 蛋白与功能 | UniProt、GO、KEGG、Reactome、STRING |
| 化合物与活性 | ChEMBL、BindingDB、PubChem、DrugBank、DrugCentral |
| 疾病与遗传证据 | Open Targets、ClinVar、GWAS Catalog、Ontology |
| 结构信息 | PDB、SIFTS、SAbDab |
| 临床试验 | ClinicalTrials/AACT、ChEMBL NCT 映射 |
| 抗体与 ADC | TheraSAbDab、SAbDab、ADCdb |
| 安全性与依赖性 | SIDER、DrugBank、DepMap |

## 7. 数据处理流程

数据处理从 Bronze 到 Silver 再到 Gold。Bronze 下载原始文件并记录元数据；Silver 将不同来源解析为 SQLite；Gold 将银层数据导出为 Neo4j CSV 并导入图数据库，同时生成实体文本写入 Qdrant。

应用层不会直接依赖原始文件，而是通过图谱、向量库和银层扩展查询提供稳定服务。

| 项目 | 说明 |
|---|---|
| 1 | 下载原始数据并记录版本 |
| 2 | 解析并写入银层 SQLite |
| 3 | 导出 Neo4j 批量导入 CSV |
| 4 | 导入 Neo4j 并创建索引 |
| 5 | 构建 Qdrant 向量集合 |
| 6 | 启动应用并提供自然语言查询 |

## 8. 知识图谱设计

知识图谱围绕药物发现的关键实体和关系设计。核心节点包括 Compound、Protein、Gene、Disease、Variant、ClinicalTrial、PDBEntry、Antibody、ADC、GOTerm、Pathway 等。核心关系包括 TARGETS、HAS_INDICATION、TESTED_IN、STUDIES、ASSOCIATED_WITH、PARTICIPATES_IN、ANNOTATED_WITH、HAS_STRUCTURE、HAS_SIDE_EFFECT 和 INTERACTS_WITH。

| 项目 | 说明 |
|---|---|
| Compound | 化合物和药物实体 |
| Protein | 蛋白质和治疗靶点 |
| Disease | 疾病和本体术语 |
| ClinicalTrial | 临床试验记录 |
| Variant | 遗传变异 |
| Antibody/ADC | 抗体和抗体偶联药物 |
| Pathway/GOTerm | 通路和功能注释 |

## 9. 向量索引设计

向量索引用于语义召回、模糊实体定位和自然语言问题入口。系统为 proteins、compounds、diseases、clinical_trials、variants、antibodies、adcs、go_terms、pathways、side_effects 等集合生成文本描述并写入 Qdrant。

| 项目 | 说明 |
|---|---|
| proteins | 蛋白名称、基因名、功能描述 |
| compounds | 化合物名称、结构和药物信息 |
| diseases | 疾病名称、来源和定义 |
| clinical_trials | 试验标题、分期、状态和入组信息 |
| variants | 变异、rsID、基因符号和临床意义 |
| adcs/antibodies | ADC 和抗体相关描述 |

## 10. 应用层功能模块

应用层位于 app/ 目录，负责用户交互、查询路由、LLM 调用、结果组织和系统管理。QueryEngine 是主查询引擎，TemplateEngine 负责模板查询，CypherRetriever 负责 LLM 生成 Cypher，VectorRetriever 负责语义检索，ReportEngine 负责实体报告。

| 项目 | 说明 |
|---|---|
| app/ui/app.py | Gradio 主入口 |
| app/engine/engine.py | 主查询引擎 |
| app/engine/template.py | 模板查询 |
| app/retriever/cypher.py | LLM 生成 Cypher |
| app/retriever/vector.py | Qdrant 检索 |
| app/retriever/graph.py | 图遍历 |
| app/memory/ | 短期会话记忆 |
| app/db/ | 用户、日志、反馈 |

## 11. 查询策略说明

系统支持 auto、template、cypher、graph、vector 五种查询策略。auto 为默认策略，会优先使用模板查询，再按情况降级到 Cypher、图遍历和向量检索。

| 项目 | 说明 |
|---|---|
| auto | 自动路由，推荐普通用户使用 |
| template | 只使用预定义查询模板 |
| cypher | 由 LLM 生成 Cypher 查询 Neo4j |
| graph | 向量命中实体后进行图遍历 |
| vector | 仅进行语义向量检索 |

## 12. 检索约束型 LLM 机制

系统要求 LLM 基于检索结果生成答案，而不是依赖模型训练记忆。检索结果以结构化 rows 形式传入，模型负责摘要、排序、解释和生成自然语言回答。

模板优先策略可降低 LLM 生成错误 Cypher 的风险。用户反馈可以反向推动 query_library 更新，将高频失败问题转化为稳定模板。

| 项目 | 说明 |
|---|---|
| 模板约束 | 使用 query_library 中验证过的 Cypher 模板 |
| Schema 约束 | 在 cypher.py 中维护图谱 schema 摘要 |
| 数据约束 | 答案上下文只包含检索结果 |
| 导出约束 | 完整数据可下载复查 |

## 13. 短期会话记忆

系统通过 SessionContext 保存会话中出现过的实体，用于解析 它这个药上面那个靶点等指代表达。该记忆仅在当前会话中使用，不作为长期知识库。

| 项目 | 说明 |
|---|---|
| SessionContext | 会话上下文容器 |
| MentionedEntity | 记录实体名、类型、ID、别名和轮次 |
| resolver.py | 指代消解 |
| extractor.py | 从结果和参数中提取实体 |

## 14. 用户与权限管理

系统支持管理员和普通用户。首次启动时创建默认管理员账号，普通用户通过邀请码注册。系统记录查询日志、token 消耗、运行耗时和用户反馈，便于后续维护和评估。

| 项目 | 说明 |
|---|---|
| 登录 | 用户名密码验证 |
| 注册 | 邀请码注册 |
| 管理员后台 | 用户、邀请码、日志、反馈管理 |
| 查询日志 | 记录问题、策略、LLM、耗时和结果数量 |
| 反馈 | 记录好评、差评和期望答案 |

## 15. 运行环境要求

推荐在 Linux 服务器上部署，使用 conda 环境 knowledgeos。系统依赖 Neo4j、Qdrant 和外部 LLM API。由于图谱和向量数据较大，建议使用较高内存和充足磁盘空间。

| 项目 | 说明 |
|---|---|
| 操作系统 | Linux 服务器 |
| Python | 3.10 或 3.11 |
| 内存 | 建议 32GB 及以上 |
| 磁盘 | 建议 100GB 及以上 |
| 数据库 | Neo4j 5.x、Qdrant |
| 网络 | 可访问数据源和 LLM API |

## 16. 配置文件说明

应用配置文件为 app/config.yaml，包含 LLM 提供商、Neo4j、Qdrant、检索参数和服务端口。生产环境应妥善保护 API Key 和数据库密码。

| 项目 | 说明 |
|---|---|
| llm | 默认 LLM 提供商和 API Key |
| neo4j | uri、用户名和密码 |
| qdrant | host 和 port |
| retrieval | top_k、cypher_retry 等参数 |
| server | host 和 ui_port |

## 17. 部署流程

部署前需准备 Python 环境、Neo4j、Qdrant、LLM API Key 和数据文件。推荐先检查银层数据库，再构建或导入金层图谱和向量索引，最后启动 Web 应用。

| 项目 | 说明 |
|---|---|
| 进入项目 | cd /home/wjl/pharmabrain_medal |
| 激活环境 | conda activate knowledgeos |
| 导出 KG | python -m gold.kg.run_export |
| 导入 Neo4j | python -m gold.kg.run_import --run --csv-root /csv |
| 构建向量 | python -m gold.vector.run_index |
| 启动应用 | python -m app.ui.app |

## 18. 启动与停止

启动前应确认 Neo4j 和 Qdrant 正常运行。应用可前台调试启动，也可使用 nohup 后台启动。停止时通过进程号 kill。

| 项目 | 说明 |
|---|---|
| 后台启动 | nohup /data/miniconda3/envs/knowledgeos/bin/python -u -m app.ui.app > logs/ui.log 2>&1 & |
| 查看日志 | tail -f logs/ui.log |
| 查看进程 | ps aux | grep app.ui.app |
| 停止服务 | kill 进程号 |
| 检查 Qdrant | curl http://localhost:6333/healthz |

## 19. 用户使用流程

用户通过浏览器访问系统地址，登录后进入查询界面。选择 LLM 和查询策略后输入问题，系统返回答案、来源、token、耗时和可下载结果。

| 项目 | 说明 |
|---|---|
| 1 | 打开 Web 地址 |
| 2 | 登录或使用邀请码注册 |
| 3 | 选择 LLM 提供商和查询策略 |
| 4 | 输入自然语言问题 |
| 5 | 查看答案、来源和检索结果 |
| 6 | 下载数据或生成实体报告 |
| 7 | 提交反馈 |

## 20. 典型查询示例

以下问题可用于演示和验收。实际结果取决于当前数据版本、图谱状态和 LLM 配置。

| 项目 | 说明 |
|---|---|
| EGFR 靶点有哪些高活性小分子？ | 返回化合物和活性值 |
| HER2 靶点有哪些 ADC 药物？ | 返回 ADC 相关信息 |
| 乳腺癌相关临床试验有哪些？ | 返回 NCT、分期和状态 |
| STAT3 相关通路有哪些？ | 返回通路和功能信息 |
| 它的临床试验有哪些？ | 测试短期会话记忆 |

## 21. 结果导出与报告

系统支持大结果集自动保存 CSV，并支持实体档案报告生成。导出结果可用于 Excel 分析、项目汇报、论文整理和人工复核。

| 项目 | 说明 |
|---|---|
| CSV | 完整结构化数据 |
| Excel | 摘要和数据表 |
| JSON | 程序读取 |
| Markdown | 文本报告 |
| Word | 实体档案和交付文档 |

## 22. 测试与验证

建议建立固定测试问题集，覆盖 drug-target、disease-drug、ADC、clinical trial、protein info、variant、pathway 等问题类型。每次数据或模板更新后均应回归测试。

| 项目 | 说明 |
|---|---|
| 数据完整性 | 检查 SQLite 表和记录数 |
| 图谱测试 | 检查 Neo4j 节点、边和索引 |
| 向量测试 | 检查 Qdrant 集合和点数量 |
| 模板测试 | 验证 query_library 填参和执行 |
| UI 测试 | 登录、查询、下载、报告、反馈 |
| 性能测试 | 记录耗时、token 和结果数量 |

## 23. 维护与更新

维护工作包括数据源更新、银层重建、图谱导入、向量重建、查询模板维护、配置更新和日志排查。建议每次维护记录命令、版本、结果和异常。

| 项目 | 说明 |
|---|---|
| 数据更新 | 检查下载地址和版本 |
| 银层重建 | 表结构变化时 force 重跑 |
| 图谱更新 | 重新导出和导入 KG |
| 向量更新 | 重新运行 run_index |
| 模板更新 | 根据反馈维护 query_library |
| 日志排查 | 查看 logs/ui.log 和服务日志 |

## 24. 常见问题

系统运行中常见问题包括登录失败、注册失败、查询超时、模板无结果、Cypher 执行失败、Qdrant 连接失败和报告生成失败。管理员应结合 UI 提示和日志定位问题。

| 项目 | 说明 |
|---|---|
| 无法登录 | 检查用户库和密码 |
| 注册失败 | 检查邀请码 |
| 查询超时 | 缩小问题或检查 Neo4j/LLM |
| 模板无结果 | 补充或修正 query_library |
| Cypher 失败 | 更新 schema 摘要或使用模板 |
| 向量失败 | 检查 Qdrant 服务 |
| 报告失败 | 输入更明确实体名并查看日志 |

## 25. 安全与合规

PharmaBrain 是研究辅助软件，不是临床决策系统。输出结果应由专业人员复核。API Key、数据库密码、用户信息和查询日志应受到访问控制。

| 项目 | 说明 |
|---|---|
| API Key | 不得公开提交 |
| 用户信息 | 限制管理员访问 |
| 查询日志 | 可能包含研究问题，应妥善保护 |
| 研究用途 | 不替代实验验证或临床判断 |
| 公网部署 | 建议 HTTPS、反向代理和防火墙 |

## 26. 扩展开发

后续可扩展新数据源、新节点和关系、新向量集合、新查询模板、AgentEngine 和可视化分析功能。扩展时应保持 Bronze/Silver/Gold 分层，不建议在应用层硬编码临时数据。

| 项目 | 说明 |
|---|---|
| 新增数据源 | 新增 adapters/xxx/bronze.py 和 silver.py |
| 新增关系 | 更新 gold/kg/exporters 和 schema |
| 新增向量集合 | 更新 text_builder 和 indexer |
| 新增模板 | 维护 app/query_library |
| 新增 Agent | 封装在 QueryEngine 外层 |
| 新增 UI | 扩展 app/ui 并保持日志记录 |

## 27. 版本管理与交付物

建议对代码版本、数据版本、图谱版本、向量版本和文档版本分别记录。交付时应包含源代码、配置示例、程序说明文档、用户手册、测试记录、图表材料和论文材料。

| 项目 | 说明 |
|---|---|
| 源代码 | 完整项目代码 |
| 配置示例 | app/config.yaml.example |
| 说明文档 | 本文档 |
| 测试记录 | 问题集和结果 |
| 图表材料 | 图片构建目录 |
| 论文材料 | 标题、摘要、引言、结果与讨论 |

## 28. 命令速查

常用命令如下：
cd /home/wjl/pharmabrain_medal
conda activate knowledgeos
python -m gold.kg.run_export
python -m gold.kg.run_import --run --csv-root /csv
python -m gold.vector.run_index
nohup /data/miniconda3/envs/knowledgeos/bin/python -u -m app.ui.app > logs/ui.log 2>&1 &
tail -f logs/ui.log

## 29. 结语

PharmaBrain KnowledgeOS 将多源药学数据工程、知识图谱、向量检索和检索约束型大语言模型问答结合在同一系统中，为药物发现研究提供可查询、可追溯、可导出和可扩展的软件平台。随着数据源、查询模板、实体标准化和用户反馈机制的持续完善，系统可进一步发展为面向靶点评估、药物重定位和 ADC 机会分析的智能研究助手。
