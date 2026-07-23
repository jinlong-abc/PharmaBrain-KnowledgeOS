# Disease 节点

> **节点标签**：`:Disease`
> **主键**：`term_id`（EFO:xxx / MONDO:xxx / MESH:Dxxx 格式）
> **节点数量**：EFO 16,101 + MONDO 13,634 + MeSH ~31,110，合计约 6 万
> **核心地位**：适应症-副作用-遗传关联-临床试验的汇聚节点，EFO 为跨库统一本体
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | Ontology 银层（`ontology.db` → `terms` 表）：EFO + MONDO + MeSH 三个本体合并 |
| **辅来源（属性补充）** | OMIM（omim_id）、ICD-10（icd10_code）、UMLS（umls_cui）|
| **辅来源（边关系）** | ChEMBL/DrugCentral/OT/DrugBank（HAS_INDICATION 入边）、GWAS（ASSOCIATED_WITH 入边）、ClinVar（CAUSES 入边）、Open Targets（ASSOCIATED_WITH 入边）、ClinicalTrials（STUDIES 入边）、EFO/MONDO/MeSH 层级（IS_A 出边）|

### 主节点策略（EFO 为主）

| 本体 | 主要接驳库 | 说明 |
|------|----------|------|
| **EFO** | ChEMBL（drug_indication）、GWAS Catalog、Open Targets | ChEMBL 和 GWAS/OT 均以 EFO ID 为适应症标准 ID，优先级最高 |
| **MONDO** | 跨本体映射、罕见病研究 | MONDO 覆盖罕见病更全面，作为 EFO 补充 |
| **MeSH** | SIDER、DrugCentral、PubMed | 部分数据库仅提供 MeSH ID，需 MeSH→EFO 映射 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `term_id` | TEXT **PK** | **Ontology** | `terms.term_id` | 主键，格式 EFO:xxx / MONDO:xxx / MESH:Dxxx |
| `name` | TEXT | **Ontology** | `terms.name` | 疾病/表型名称，100% 填充 |
| `ontology_source` | TEXT | **Ontology** | `terms.ontology_source` | EFO / MONDO / MeSH |
| `definition` | TEXT | **Ontology** | `terms.definition` | 本体定义文本（向量库核心字段）|

### 2.2 跨库 ID 别名属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `omim_id` | TEXT | **Ontology** | `term_xrefs` WHERE db=`OMIM` | OMIM 疾病 ID（孟德尔遗传病）|
| `icd10_code` | TEXT | **Ontology** | `term_xrefs` WHERE db=`ICD10` | ICD-10 临床编码 |
| `umls_cui` | TEXT | **Ontology** | `term_xrefs` WHERE db=`UMLS` | UMLS 概念 ID，MedDRA 接驳键 |
| `mondo_id` | TEXT | **Ontology** | `term_xrefs` WHERE db=`MONDO` | MONDO ID（当主键为 EFO 时）|

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:Disease` | 所有节点默认标签 | V1/V2/V3 |

> **本体合并说明**：EFO、MONDO、MeSH 三个本体的疾病术语均以 `:Disease` 单一标签入库，通过 `ontology_source` 属性区分来源。三个本体间的跨本体等价关系（owl:equivalentClass）在 `IS_A` 边中以 `relation_type='equivalent'` 标注，或通过 `term_xrefs` 属性互相引用。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `IS_A` | `Disease` | **Ontology** | `term_hierarchy`（is_a 关系）| `relation_type`（is_a/part_of）| ~数十万条（三个本体的层级边）| V1/V2/V3 |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `HAS_INDICATION` | `Compound` | **ChEMBL** | `max_phase_for_ind`, `source_db='ChEMBL'` | ~数十万条 | V1/V2/V3 |
| `HAS_INDICATION` | `Compound` | **DrugCentral** | `source_db='DrugCentral'` | ~数万条 | V2/V3 |
| `HAS_INDICATION` | `Compound` | **DrugBank** | `source_db='DrugBank'` | ~数万条 | V2/V3 |
| `HAS_INDICATION` | `Antibody` | **TheraSAbDab** | `source_db='TheraSAbDab'` | ~数千条 | V2/V3 |
| `ASSOCIATED_WITH` | `Variant` | **GWAS Catalog** | `p_value`, `odds_ratio`, `beta`, `source_db='GWAS'` | ~5万条（显著关联）| V2/V3 |
| `CAUSES` | `Variant` | **ClinVar** | `clinical_significance`, `review_status`, `source_db='ClinVar'` | ~50万条（Pathogenic/Likely pathogenic）| V2/V3 |
| `ASSOCIATED_WITH` | `Gene` | **Open Targets** | `overall_score`, `genetic_score`, `literature_score` | ~百万条（score≥0.1）| V2/V3 |
| `STUDIES` | `ClinicalTrial` | **ClinicalTrials.gov** | `source_db='ClinicalTrials'` | ~数十万条 | V2/V3 |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `term_id`（EFO）| 主键 | ChEMBL `drug_indication.efo_id`、GWAS Catalog `efotrait`、Open Targets `disease_id` | ⭐⭐⭐⭐⭐ 精确，EFO 为药物发现标准本体 |
| `term_id`（MONDO）| 主键 | MONDO 本体层级边、跨本体映射 | ⭐⭐⭐⭐⭐ 精确（MONDO 内部）|
| `term_id`（MeSH）| 主键 | SIDER `se_nlp_indication.umls_cui`（需 MeSH↔UMLS 映射）、DrugCentral | ⭐⭐⭐ 需经过 UMLS 中转，存在映射缺失 |
| `umls_cui` | 属性 | SIDER（MedDRA↔UMLS）、DrugCentral | ⭐⭐⭐⭐ 基本可靠，UMLS 覆盖率高 |
| `omim_id` | 属性 | OMIM 孟德尔遗传病、ClinVar 疾病条件 | ⭐⭐⭐⭐ 精确（遗传病场景）|
| `icd10_code` | 属性 | ClinicalTrials `conditions`（ICD-10 编码时）| ⭐⭐⭐ 临床编码体系与本体存在颗粒度差异 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/ontology/外挂向量库笔记.md`

**文本字段优先级**：

```
1. definition     ← Ontology terms.definition（本体官方定义，向量库核心）
2. name           ← Ontology terms.name（疾病名称，标识字段）
```

**文本模板**：

```
{name} ({term_id})
Ontology: {ontology_source} | OMIM: {omim_id} | ICD10: {icd10_code}
Definition: {definition}
```

**Payload 过滤字段**：`node_type='Disease'`、`ontology_source`（EFO/MONDO/MeSH）、`omim_id`

---

## 8. 典型查询示例

```cypher
// 找所有靶向 HER2（ERBB2）的已批准适应症
MATCH (c:Compound)-[r:HAS_INDICATION]->(d:Disease)
WHERE EXISTS {
    MATCH (c)-[:TARGETS]->(p:Protein {gene_name: 'ERBB2'})
}
AND c.max_phase = 4
RETURN c.pref_name, d.name, d.term_id ORDER BY d.name

// 找乳腺癌的所有子类型（IS_A 层级向下遍历）
MATCH path=(d:Disease)-[:IS_A*1..3]->(parent:Disease)
WHERE parent.name CONTAINS 'breast cancer'
RETURN d.name, d.term_id, length(path) AS depth ORDER BY depth

// 找与 BRCA1 基因相关的所有疾病（Open Targets 遗传证据）
MATCH (g:Gene {hgnc_symbol: 'BRCA1'})-[r:ASSOCIATED_WITH]->(d:Disease)
WHERE r.genetic_score >= 0.5
RETURN d.name, r.overall_score, r.genetic_score ORDER BY r.genetic_score DESC

// 找有临床试验在研的罕见病（MONDO 本体 + ClinicalTrial 关联）
MATCH (ct:ClinicalTrial)-[:STUDIES]->(d:Disease)
WHERE d.ontology_source = 'MONDO' AND ct.status = 'RECRUITING'
RETURN d.name, count(ct) AS trial_count ORDER BY trial_count DESC LIMIT 20
```
