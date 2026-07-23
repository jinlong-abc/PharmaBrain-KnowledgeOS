# PharmaBrain 向量库设计文档

## 1. 定位与目标

向量库是 KG（Neo4j）的语义检索层，服务于以下五个独立用途：

1. **实体链接**：将用户自然语言描述映射到 KG 具体节点（"奥希替尼"→Compound节点）
2. **相似实体发现**：功能相似蛋白、机制相似药物、跨本体近义疾病
3. **RAG 增强生成**：报告生成时补充背景知识文本，丰富 LLM 输入
4. **文献联合检索**：未来与论文摘要库联合，实现"文献+KG"双路召回
5. **数据质量辅助**：检测重复/近义节点，辅助跨本体对齐（EFO/MONDO重叠）

向量库**不替代** Neo4j，关系查询、路径遍历、聚合统计全部仍走 Cypher。

---

## 2. 整体架构

```
用户自然语言输入
        ↓
   向量语义检索（Qdrant）
        ↓
   候选实体列表（含节点ID）
        ↓
   Cypher 生成（LLM Tool Call）
        ↓
   Neo4j 精确查询
        ↓
   结果聚合 → LLM 报告生成
```

---

## 3. 技术选型

| 组件 | 选型 | 理由 |
|------|------|------|
| 向量数据库 | **Qdrant** | 本地部署，支持命名集合+过滤，Docker 一键启动 |
| Embedding 模型 | **BAAI/bge-m3** | 中英双语，1024 维，本地推理无 API 费用 |
| 向量维度 | 1024 | bge-m3 输出维度 |
| 距离度量 | cosine | 文本语义相似度标准选择 |
| 批量推理 | sentence-transformers | 支持 GPU 加速，批量 encode |

备选 Embedding：`text-embedding-3-small`（OpenAI，768维，需联网）

---

## 4. 集合选择决策

按五个用途综合评估所有 KG 节点类型：

| 节点 | 实体链接 | 相似发现 | RAG补充 | 文献检索 | 数据质量 | 决策 |
|------|---------|---------|---------|---------|---------|------|
| Protein | ★★★ | ★★★ 功能相似蛋白 | ★★★ | ★★★ | ★★ | **必做** |
| Compound | ★★★ | ★★★ 机制相似药物 | ★★★ | ★★★ | ★★ | **必做** |
| Disease | ★★★ | ★★★ 跨本体合并 | ★★★ | ★★★ | ★★★ EFO/MONDO重叠 | **必做** |
| GOTerm | ★★ | ★★★ 功能聚类 | ★★★ 背景知识 | ★★ | ★★★ 近义term多 | **必做** |
| Pathway | ★★ | ★★★ 相似通路 | ★★★ | ★★ | ★★ KEGG/Reactome重叠 | **必做** |
| SideEffect | ★★★ | ★★ | ★★ | ★ | ★★★ MedDRA近义词多 | **必做** |
| Antibody | ★★★ | ★★★ 相似抗体 | ★★ | ★★ | ★★ | **必做** |
| ClinicalTrial | ★★ | ★★★ 相似试验查重 | ★★★ | ★★★ | ★★★ 重复设计检测 | **必做** |
| Variant | ★★ | ★★ | ★★★ | ★★ | ★ | **做（ClinVar部分）** |
| ADC | ★★★ | ★★★ 相似ADC | ★★ | ★★ | ★★ | **必做** |
| Gene | ★★ | ★★ 与Protein重叠 | ★★ | ★★ | ★ | **合并进Protein** |
| CellLine | ★ | ★★ | ★ | ★ | ★ | 可选（后期） |
| AMP | ★ | ★★★ 序列功能相似 | ★ | ★★ | ★ | 可选（后期） |
| ECNumber | ★ | ★★ 酶功能聚类 | ★★ | ★ | ★★ | 可选（后期） |
| PDBEntry | ★ | ★ title太短 | ★ | ★ | ★ | 不做 |
| SubcellularLocation | ✗ | ✗ 仅245条 | ✗ | ✗ | ✗ | 不做 |
| GermlineGene | ✗ | ★ | ✗ | ✗ | ✗ | 不做 |

**最终：10 个集合**（Gene 合并进 Protein，不单独建集合）

---

## 5. 集合详细设计

### 5.1 proteins

| 字段 | 说明 |
|------|------|
| id | `uniprot_id`（如 `P00533`）|
| payload.node_id | Neo4j 中 `:ID(Protein)` |
| payload.gene_name | HGNC 基因符号 |
| payload.organism | `Homo sapiens` / `Mus musculus` |
| payload.tier | 1/2/3 |

**文本模板**：
```
{gene_name}（{uniprot_id}）是{organism}的蛋白质，全名"{protein_name}"。
{ot_description}
功能：{function_text[:300]}
参与通路：{pathway_names}。已知靶向药物：{drug_names}。
亚细胞定位：{locations}。GO分类：{go_terms}。
编码基因：{hgnc_symbol}（{ensembl_gene_id}）。
```

> 银层补充：`opentargets.targets.description` + `approved_name`

估计条目数：~4 万（含鼠源后）

---

### 5.2 compounds

过滤条件：`pref_name IS NOT NULL OR max_phase >= 1`

| 字段 | 说明 |
|------|------|
| id | `standard_inchi_key` |
| payload.chembl_id | ChEMBL ID |
| payload.max_phase | 最高临床阶段（float）|
| payload.molecule_type | Small molecule 等 |

**文本模板**：
```
{pref_name}（{chembl_id}）是一种{molecule_type}，临床阶段：{max_phase_label}。
{db_description}
适应症：{db_indication}
作用机制：{db_mechanism}
靶向蛋白：{target_gene_names}。
```

> 银层补充：`drugbank.drugs.description/indication/mechanism`

估计条目数：~4 万

---

### 5.3 diseases

| 字段 | 说明 |
|------|------|
| id | `term_id`（如 `EFO:0000616`）|
| payload.ontology_source | EFO / MONDO / MeSH |
| payload.name | 疾病名称 |

**文本模板**：
```
{name}（{term_id}，{ontology_source}）。
定义：{definition[:300]}。
相关变异数：{variant_count}，临床试验数：{trial_count}，相关药物数：{drug_count}。
```

估计条目数：~15 万

---

### 5.4 go_terms

| 字段 | 说明 |
|------|------|
| id | `go_id`（如 `GO:0006915`）|
| payload.namespace | biological_process / molecular_function / cellular_component |
| payload.name | GO term 名称 |

**文本模板**：
```
{name}（{go_id}）属于{namespace}。
定义：{definition[:300]}。
注释蛋白数：{protein_count}。
```

> 用途重点：数据质量（发现近义/父子term冗余）+ RAG背景知识补充

估计条目数：~3.9 万

---

### 5.5 pathways

| 字段 | 说明 |
|------|------|
| id | `pathway_id` |
| payload.source | KEGG / Reactome |
| payload.name | 通路名称 |

**文本模板**：
```
{name}（{pathway_id}，{source}）通路。
{kegg_description}
参与蛋白：{top_protein_names}。参与化合物数：{compound_count}。
```

> 银层补充：`kegg.pathways.description`（KEGG通路有背景描述，Reactome无）

估计条目数：~2.4 千

---

### 5.6 side_effects

| 字段 | 说明 |
|------|------|
| id | `meddra_cui` |
| payload.name | MedDRA 标准术语 |

**文本模板**：
```
{name}（MedDRA:{meddra_cui}）是一种药物副作用。
相关药物数：{drug_count}。
```

> 用途重点：实体链接（用户"肝毒性"→"hepatotoxicity"）+ 数据质量（MedDRA近义术语合并）

估计条目数：~4.3 千

---

### 5.7 antibodies

| 字段 | 说明 |
|------|------|
| id | `antibody_id`（`THERA:xxx` / `SABDAB:xxx`）|
| payload.source_db | TheraSAbDab / SAbDab |
| payload.antibody_type | Whole mAb / Fab / Bispecific 等 |

**文本模板**：
```
{name}（{antibody_id}）是一种{antibody_type}抗体，来源：{source_db}。
重链同型：{heavy_chain_isotype}。靶向抗原：{target_protein_names}。
```

估计条目数：~1.2 万

---

### 5.8 clinical_trials

| 字段 | 说明 |
|------|------|
| id | `nct_id` |
| payload.status | 试验状态 |
| payload.phase | 临床阶段 |

**文本模板**：
```
临床试验 {nct_id}：{title}。
状态：{status}，阶段：{phase}。
适应症：{condition_names}。干预措施：{intervention_names}。
```

> 用途重点：相似试验查重 + RAG补充

估计条目数：~44 万

---

### 5.9 variants

仅索引 ClinVar Pathogenic/Likely pathogenic：

| 字段 | 说明 |
|------|------|
| id | `variant_id`（`ClinVar:xxx`）|
| payload.clinical_significance | 临床意义 |
| payload.chromosome | 染色体 |

**文本模板**：
```
变异 {rsid}（{chromosome}:{position} {ref}>{alt}）。
临床意义：{clinical_significance}，审核状态：{review_status}。
相关基因：{gene_name}，相关疾病：{disease_names}。
```

估计条目数：~30 万

---

### 5.10 adcs

| 字段 | 说明 |
|------|------|
| id | `adc_id` |
| payload.drug_status | 上市/临床阶段 |
| payload.adc_name | ADC 药物名称 |

**文本模板**：
```
{adc_name}（{adc_id}）是一种ADC药物，状态：{drug_status}。
抗体组分：{antibody_name}。载药：{payload_name}，机制：{payload_mechanism}。
靶向抗原：{antigen_name}。适应症：{indication_names}。
```

估计条目数：~115

---

## 6. 文本生成策略

### 模板化自然语言（Template-filled Natural Language）

不调用 LLM，用固定模板 + 字段填槽批量生成：

**原则**：
- 把**一跳邻居**的关键信息聚合进来（药物名、通路名、疾病名）
- 字段缺失时优雅降级（空字段跳过对应句子）
- 文本长度控制在 **300-500 tokens**

**示例（Protein）**：
```
EGFR（P00533）是Homo sapiens的蛋白质，全名"Epidermal growth factor receptor"。
Receptor tyrosine kinase binding to its ligand, which stimulates kinase activity.
功能：受体酪氨酸激酶，与EGF结合后激活下游信号通路，调控细胞增殖分化。
参与通路：EGFR信号通路、PI3K-AKT通路、MAPK级联。
已知靶向药物：奥希替尼、吉非替尼、厄洛替尼。
亚细胞定位：细胞膜、细胞质。编码基因：EGFR（ENSG00000146648）。
```

---

## 7. 数据流与混合读取策略

```
Neo4j (pharmabrain-kg)          银层 SQLite（rich text）
        ↓  关系/邻居聚合                ↓  长文本字段
        └──────────── text_builder/*.py ──────────────┘
                            ↓  模板填槽 → 自然语言文本
                      indexer/*.py
                            ↓  bge-m3 batch encode（GPU）
                       Qdrant 集合
                            ↓  upsert（id + vector + payload）
```

### 各集合文本来源明细

| 集合 | 来自 Neo4j | 来自银层 SQLite |
|------|-----------|---------------|
| proteins | gene_name, organism, locations, go_terms, pathway_names, drug_names | `opentargets`: description, approved_name |
| compounds | pref_name, chembl_id, max_phase, target_names, indication_names | `drugbank`: description, indication, mechanism |
| diseases | name, term_id, definition, variant_count, trial_count | 已在Neo4j，直接读 |
| go_terms | go_id, name, namespace, definition, protein_count | 已在Neo4j，直接读 |
| pathways | name, pathway_id, source, protein_count | `kegg`: description |
| side_effects | name, meddra_cui, drug_count | 已在Neo4j，直接读 |
| antibodies | name, antibody_id, type, target_names | 已在Neo4j，直接读 |
| clinical_trials | nct_id, title, status, phase, conditions | 已在Neo4j，直接读 |
| variants | rsid, chromosome, position, clinsig, disease_names | `gwas.studies`: title |
| adcs | name, status, payload_mechanism, indications | `adcdb`: payloads.mechanism |

### 为什么不把富文本加入 Neo4j

Neo4j 是图查询引擎，长文本字段会增大体积、拖慢节点扫描，且 Cypher 不做文本分析。这些文本**只在向量化时需要一次**，直接读银层 SQLite 即可。

---

## 8. 目录结构

```
gold/vector/
├── DESIGN.md                    # 本文档
├── config.py                    # Qdrant 连接、模型配置
├── text_builder/
│   ├── __init__.py
│   ├── base.py                  # BaseTextBuilder 抽象基类
│   ├── protein.py               # 含 Gene 信息，合并两者
│   ├── compound.py
│   ├── disease.py
│   ├── go_term.py
│   ├── pathway.py
│   ├── side_effect.py
│   ├── antibody.py
│   ├── clinical_trial.py
│   ├── variant.py
│   └── adc.py
├── indexer/
│   ├── __init__.py
│   ├── base.py                  # BaseIndexer（embedding + upsert）
│   ├── protein.py
│   ├── compound.py
│   ├── disease.py
│   ├── go_term.py
│   ├── pathway.py
│   ├── side_effect.py
│   ├── antibody.py
│   ├── clinical_trial.py
│   ├── variant.py
│   └── adc.py
├── run_index.py                 # CLI 主入口
└── README.md
```

---

## 9. run_index.py CLI 设计

```bash
# 全量索引所有集合
python -m gold.vector.run_index

# 只索引指定集合
python -m gold.vector.run_index --only proteins
python -m gold.vector.run_index --only compounds diseases

# 强制重建
python -m gold.vector.run_index --force --only proteins

# 调试：只构建文本不入库
python -m gold.vector.run_index --dry-run --only proteins --limit 10
```

---

## 10. Qdrant 部署

```bash
docker run -d \
  --name pharmabrain-qdrant \
  -p 6333:6333 \
  -v $(pwd)/data/qdrant:/qdrant/storage \
  qdrant/qdrant:latest
```

Dashboard：http://localhost:6333/dashboard

---

## 11. 规模估算

| 集合 | 条目数 | 预计 embed 时间（bge-m3 GPU）|
|------|--------|---------------------------|
| proteins | ~4 万 | ~5 分钟 |
| compounds | ~4 万 | ~5 分钟 |
| diseases | ~15 万 | ~20 分钟 |
| go_terms | ~3.9 万 | ~5 分钟 |
| pathways | ~2.4 千 | <1 分钟 |
| side_effects | ~4.3 千 | <1 分钟 |
| antibodies | ~1.2 万 | ~2 分钟 |
| clinical_trials | ~44 万 | ~60 分钟 |
| variants | ~30 万 | ~40 分钟 |
| adcs | ~115 | <1 分钟 |
| **合计** | **~102 万** | **~2.5 小时** |

---

## 12. 已知限制与待决策项

| 问题 | 当前决策 | 备注 |
|------|---------|------|
| Compound 全量 240 万太大 | 只索引有名称或有靶标的 ~4 万 | 研究化合物无名称无实体链接价值 |
| ADC target_antigen 银层缺失 | ADC文本暂不含靶抗原 | 待 ADCdb 银层修复后补充 |
| CellLine / AMP / ECNumber | 暂不做，后期按需加 | 用途相对小众 |
| 增量更新 | 按主键 upsert | Qdrant 原生支持 point upsert |
| 向量维度固定 | 1024（bge-m3）| 切换模型需重建全部集合 |
