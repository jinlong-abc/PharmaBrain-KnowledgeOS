# SideEffect 节点

> **节点标签**：`:SideEffect`
> **主键**：`meddra_id`（MedDRA PT 级 CUI，如 `C0027947`）
> **节点数量**：~5,110条（SIDER NLP_indication 可用部分）+ DrugCentral 补充
> **核心地位**：药物安全性信息节点，连接化合物与不良反应 MedDRA 术语
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | SIDER（`sider.db` 银层，`se_nlp_indication` 表）~5,110条 NLP 提取的不良反应 |
| **辅来源（属性补充）** | DrugCentral 副作用数据（`drugcentral.db` 银层）|
| **辅来源（边关系）** | Compound（HAS_SIDE_EFFECT 入边，来自 SIDER 和 DrugCentral）|

### SIDER 已知数据质量问题

| 字段 | 问题描述 | 影响 |
|------|---------|------|
| `atc_codes` | 100% NULL，ATC 编码完全缺失 | 无法按药物分类聚合 SIDER 副作用 |
| `freq_description` | 频率描述不统一（"common"/"rare"/数字混杂）| 频率字段不可直接用于过滤，需清洗 |
| 可用数据部分 | 仅 `nlp_indication` 表可用（NLP 从药品说明书提取）| SIDER 原始 `side_effects` 表质量差，已排除 |
| STITCH ID | SIDER 使用 STITCH compound ID，需通过 InChIKey 映射至 Compound 节点 | 映射覆盖率依赖 ChEMBL-STITCH 对齐 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `meddra_id` | TEXT **PK** | **SIDER** / **DrugCentral** | `se_nlp_indication.umls_concept_id` | 主键，MedDRA UMLS CUI（如 C0027947）|
| `meddra_term` | TEXT | **SIDER** / **MedDRA** | `se_nlp_indication.concept_name` | MedDRA 术语名称（如 "Nausea"），100% 填充 |
| `meddra_type` | TEXT | **MedDRA** | — | MedDRA 层级：PT（优选术语）/ HLT（高层术语）/ SOC（系统器官分类）|

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:SideEffect` | 所有节点默认标签 | V2 only |

> **V2 only 说明**：SideEffect 作为独立节点仅存在于 V2 全量版。
> **V3 说明**：V3 均衡版中 SideEffect 降级为 Compound 节点的属性列表 `side_effects[]`（存储 meddra_term 文本），不建独立节点，也不建 `HAS_SIDE_EFFECT` 边。
> **V1 说明**：V1 精简版中，SIDER 副作用直接映射到 Disease 节点（`HAS_SIDE_EFFECT` → Disease），不建独立 SideEffect 节点。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| — | — | — | — | 终点节点，无出边 | — | — |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `HAS_SIDE_EFFECT` | `Compound` | **SIDER** | `source_db='SIDER'`（freq_description 质量差，参考性使用）| ~5,110条 NLP 记录（药物-不良反应对）| V2 only |
| `HAS_SIDE_EFFECT` | `Compound` | **DrugCentral** | `source_db='DrugCentral'` | ~数万条 | V2 only |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `meddra_id`（UMLS CUI）| 主键 | SIDER `umls_concept_id`、DrugCentral 副作用表、Disease 节点（umls_cui 属性，可跨本体映射）| ⭐⭐⭐⭐ 基本可靠，UMLS 覆盖率高 |
| `meddra_term` | 属性 | MedDRA 术语树（PT→HLT→SOC 层级）| ⭐⭐⭐ 文本匹配有歧义，推荐通过 meddra_id 接驳 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/sider/外挂向量库笔记.md`

**文本字段优先级**：

```
1. meddra_term    ← MedDRA PT 术语名称（简短但标准，向量化意义有限）
```

**文本模板**：

```
Side Effect: {meddra_term} ({meddra_id})
MedDRA Level: {meddra_type}
```

**Payload 过滤字段**：`node_type='SideEffect'`、`meddra_type`（PT/HLT/SOC）

> **注意**：SideEffect 节点文本极短（仅术语名称），单独建向量索引效果有限。通常通过 Compound 节点的向量化文本（`drug_description` 包含副作用描述）间接覆盖。

---

## 8. 典型查询示例

```cypher
// 找所有会引起恶心（Nausea）的已批准药物（V2）
MATCH (c:Compound)-[:HAS_SIDE_EFFECT]->(se:SideEffect)
WHERE se.meddra_term = 'Nausea' AND c.max_phase = 4
RETURN c.pref_name, c.chembl_id ORDER BY c.pref_name

// 找 ibuprofen 的所有副作用（V2）
MATCH (c:Compound {pref_name: 'IBUPROFEN'})-[:HAS_SIDE_EFFECT]->(se:SideEffect)
RETURN se.meddra_term, se.meddra_type ORDER BY se.meddra_type

// 找副作用包含心脏毒性（Cardiotoxicity）的化合物及其靶点
MATCH (c:Compound)-[:HAS_SIDE_EFFECT]->(se:SideEffect)
WHERE se.meddra_term CONTAINS 'cardiac' OR se.meddra_term CONTAINS 'Cardio'
MATCH (c)-[:TARGETS]->(p:Protein)
WHERE p.organism = 'Homo sapiens'
RETURN c.pref_name, se.meddra_term, p.gene_name ORDER BY c.pref_name LIMIT 30

// 统计最常见的 10 种副作用（按涉及药物数量）
MATCH (c:Compound)-[:HAS_SIDE_EFFECT]->(se:SideEffect)
RETURN se.meddra_term, count(c) AS drug_count ORDER BY drug_count DESC LIMIT 10
```
