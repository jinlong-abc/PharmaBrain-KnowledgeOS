# ClinicalTrial 节点

> **节点标签**：`:ClinicalTrial`
> **主键**：`nct_id`（如 `NCT00012345`）
> **节点数量**：439,658条（全量 INTERVENTIONAL 类型临床试验）
> **核心地位**：药物临床转化证据节点，连接化合物与适应症的临床研究路径
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | ClinicalTrials.gov（`clinicaltrials.db` 银层，`studies` 表，439,658条 INTERVENTIONAL 试验）|
| **辅来源（属性补充）** | ChEMBL-NCT 映射（药物 ChEMBL ID 与 NCT ID 的对应，用于建立 `Compound→ClinicalTrial` 边）|
| **辅来源（边关系）** | Compound（TESTED_IN 入边，通过 ChEMBL-NCT 映射）、Disease（STUDIES 出边，通过 MeSH 条件接驳）|

### 已知数据质量问题

| 字段 | 问题描述 | 影响 |
|------|---------|------|
| `phase` | 51% NULL，大量试验未标注临床阶段 | phase 字段可用性受限，过滤时需注意 NULL 比例 |
| 药物名称 | 以自由文本存储（interventions 表），非结构化 | 需 ChEMBL-NCT 映射接驳 Compound 节点（覆盖约 76,000条）|
| 适应症 | `conditions` 表为 MeSH 描述文本，需映射到 Disease 节点 | MeSH→EFO/MONDO 映射不完整 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `nct_id` | TEXT **PK** | **ClinicalTrials** | `studies.nct_id` | 主键，ClinicalTrials.gov 注册号（NCTxxxxxxxx）|
| `title` | TEXT | **ClinicalTrials** | `studies.brief_title` | 试验简短标题（向量库核心字段）|
| `phase` | TEXT | **ClinicalTrials** | `studies.phase` | 临床阶段（Phase 1/2/3/4，51% NULL）|
| `status` | TEXT | **ClinicalTrials** | `studies.overall_status` | 试验状态（RECRUITING/COMPLETED/TERMINATED 等）|
| `start_date` | DATE | **ClinicalTrials** | `studies.start_date` | 试验开始日期 |
| `enrollment` | INT | **ClinicalTrials** | `studies.enrollment` | 计划/实际入组人数 |

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:ClinicalTrial` | 所有节点默认标签 | V2/V3 |

> **V1 说明**：V1 精简版中 ClinicalTrial 不建独立节点，临床阶段信息降级为 Compound 节点的 `max_phase` 属性（来自 ChEMBL），不保留具体试验信息。
> **V2/V3 说明**：V2 和 V3 均建独立 ClinicalTrial 节点，支持药物→具体临床试验→疾病的完整路径查询。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `STUDIES` | `Disease` | **ClinicalTrials** | `conditions`（MeSH 条件表）+ MeSH→Disease 映射 | `source_db='ClinicalTrials'` | ~数十万条（试验-疾病关联）| V2/V3 |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `TESTED_IN` | `Compound` | **ChEMBL** + **ClinicalTrials** | `source_db='ChEMBL-NCT'`（ChEMBL 提供的 drug-NCT 映射）| ~76,000条（ChEMBL 收录药物的 NCT 映射）| V2/V3 |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `nct_id` | 主键 | ChEMBL `drug_indication.efo_id`（含 NCT 映射）、ChEMBL-NCT 对照表 | ⭐⭐⭐⭐⭐ 精确，NCT ID 全球唯一注册号 |
| `conditions`（文本）→ Disease | 接驳路径 | ClinicalTrials `conditions` 表（MeSH 文本）→ Disease 节点（MeSH term_id）| ⭐⭐⭐ 需 MeSH 文本→标准化 ID 映射，存在歧义和缺失 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/clinicaltrials/外挂向量库笔记.md`

**文本字段优先级**：

```
1. title          ← studies.brief_title（试验标题，最核心）
2. phase          ← 临床阶段（结构化字段，51% NULL）
3. status         ← 试验状态（RECRUITING/COMPLETED 等）
```

**文本模板**：

```
{title} (NCT: {nct_id})
Phase: {phase} | Status: {status} | Enrolled: {enrollment}
Start: {start_date}
```

**Payload 过滤字段**：`node_type='ClinicalTrial'`、`phase`、`status`、`start_date`

---

## 8. 典型查询示例

```cypher
// 找某药物（osimertinib）参与的所有临床试验及其适应症
MATCH (c:Compound {pref_name: 'OSIMERTINIB'})-[:TESTED_IN]->(ct:ClinicalTrial)-[:STUDIES]->(d:Disease)
RETURN ct.nct_id, ct.title, ct.phase, ct.status, d.name ORDER BY ct.phase

// 找肺癌相关的在研（RECRUITING）Phase 3 试验
MATCH (ct:ClinicalTrial)-[:STUDIES]->(d:Disease)
WHERE d.name CONTAINS 'lung cancer' AND ct.phase = 'Phase 3' AND ct.status = 'RECRUITING'
RETURN ct.nct_id, ct.title, ct.enrollment ORDER BY ct.enrollment DESC LIMIT 20

// 找某蛋白靶点对应的临床试验（通过 Compound 中间节点）
MATCH (c:Compound)-[:TARGETS]->(p:Protein {gene_name: 'KRAS'})
MATCH (c)-[:TESTED_IN]->(ct:ClinicalTrial)
WHERE ct.status = 'RECRUITING'
RETURN c.pref_name, ct.nct_id, ct.phase, ct.title ORDER BY ct.phase

// 统计各 Phase 的临床试验数量
MATCH (ct:ClinicalTrial)
RETURN ct.phase, count(ct) AS trial_count ORDER BY trial_count DESC
```
