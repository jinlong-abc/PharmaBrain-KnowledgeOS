# Variant 节点

> **节点标签**：`:Variant`
> **主键**：`variant_id`（ClinVar variation_id 或 GWAS rsID）
> **节点数量**：ClinVar 全量~百万，入 KG 筛选 Pathogenic/Likely pathogenic ~20-30万；GWAS 显著关联 ~5万
> **核心地位**：基因变异-疾病遗传证据链的核心节点，连接 Gene 层与 Disease 层
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | ClinVar（`clinvar.db` 银层，`variant_summary` 表）+ GWAS Catalog（`gwas.db` 银层，`gwas_associations` 表）|
| **辅来源（属性补充）** | dbSNP（rsID 补全）|
| **辅来源（边关系）** | ClinVar（CAUSES→Disease、来自 Gene 的 HAS_VARIANT 边）、GWAS（ASSOCIATED_WITH→Disease、来自 Gene 的 HAS_VARIANT 边）|

### 两大变异数据库对比

| 维度 | ClinVar | GWAS Catalog |
|------|---------|-------------|
| 主键格式 | variation_id（整数）| rsID（如 rs12345678）|
| 变异类型 | SNV/Indel/CNV/结构变异 | 主要为 SNP |
| 与疾病关系 | `CAUSES`（单基因/孟德尔遗传病，临床意义明确）| `ASSOCIATED_WITH`（复杂病/GWAS 统计关联）|
| 筛选策略 | Pathogenic + Likely pathogenic（入库约 20-30万）| p_value < 5e-8（全基因组显著性阈值）|

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `variant_id` | TEXT **PK** | **ClinVar** / **GWAS** | `variant_summary.variation_id` / `gwas_associations.snp_id_current` | 主键；ClinVar 用 variation_id，GWAS 用 rsID |
| `rsid` | TEXT | **ClinVar** / **GWAS** | `variant_summary.rs_id` / `gwas_associations.snp_id_current` | dbSNP rsID（如 rs12345678），两库共用的对齐键 |
| `source_db` | TEXT | 计算字段 | — | ClinVar / GWAS，来源数据库标识 |

### 2.2 基因组坐标属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `chromosome` | TEXT | **ClinVar** / **GWAS** | `chromosome` | 染色体编号（1-22/X/Y/MT）|
| `position` | INT | **ClinVar** / **GWAS** | `start`（ClinVar）/ `chr_pos`（GWAS）| 基因组位置（GRCh38）|
| `ref` | TEXT | **ClinVar** | `reference_allele` | 参考等位基因 |
| `alt` | TEXT | **ClinVar** | `alternate_allele` | 替代等位基因 |

### 2.3 临床/遗传学属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `clinical_significance` | TEXT | **ClinVar** | `clinical_significance` | Pathogenic / Likely pathogenic / VUS / Benign 等 |
| `review_status` | TEXT | **ClinVar** | `review_status` | 证据评审级别（practice guideline > expert panel > multiple submitters 等）|
| `p_value` | FLOAT | **GWAS** | `p_value` | GWAS 关联 p 值（仅 GWAS 来源的变异有此字段）|
| `odds_ratio` | FLOAT | **GWAS** | `odds_ratio` | 优势比（GWAS 关联强度）|
| `beta` | FLOAT | **GWAS** | `beta` | 效应量 Beta（GWAS 连续型性状）|

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:Variant` | 所有节点默认标签 | V2/V3 |

> **V1 说明**：V1 精简版中 Variant 降级为 Gene/Protein 属性，不建独立节点。
> **V2/V3 说明**：V2 和 V3 均建独立 Variant 节点，通过 `HAS_VARIANT` 边与 Gene 节点连接，支持变异-基因-疾病完整路径查询。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `ASSOCIATED_WITH` | `Disease` | **GWAS Catalog** | `gwas_associations` | `p_value`, `odds_ratio`, `beta`, `trait_name`, `source_db='GWAS'` | ~5万条（p<5e-8 显著关联）| V2/V3 |
| `CAUSES` | `Disease` | **ClinVar** | `variant_summary` + `clinvar_conditions` | `clinical_significance`, `review_status`, `source_db='ClinVar'` | ~50万条（Pathogenic/Likely pathogenic）| V2/V3 |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `HAS_VARIANT` | `Gene` | **ClinVar** | `source_db='ClinVar'` | ~百万级（全量 ClinVar 变异，入 KG 筛选后 ~20-30万）| V2/V3 |
| `HAS_VARIANT` | `Gene` | **GWAS Catalog** | `p_value`, `source_db='GWAS'` | ~5万条 | V2/V3 |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `variant_id`（ClinVar variation_id）| 主键 | ClinVar `variant_summary.variation_id` | ⭐⭐⭐⭐⭐ 精确，ClinVar 内部稳定 ID |
| `rsid` | 属性 | GWAS Catalog `snp_id_current`、dbSNP、ClinVar `rs_id`（两库对齐键）| ⭐⭐⭐⭐ 基本可靠，部分 ClinVar 变异无 rsID |
| `chromosome` + `position` + `ref` + `alt` | 属性组合 | 基因组坐标精确对齐（需同一基因组版本 GRCh38）| ⭐⭐⭐ 需版本统一，Liftover 引入误差 |

---

## 7. 向量库文本化策略（汇总）

> Variant 节点文本信息稀少，主要是基因组坐标和临床意义的结构化字段，不适合向量化。
> 通常不单独为 Variant 建向量索引；若需语义搜索，通过关联的 Disease 节点文本覆盖。
> 参考：`../银层数据整理分析/clinvar/外挂向量库笔记.md`、`../银层数据整理分析/gwas/外挂向量库笔记.md`

**文本模板**（若需单独索引时）：

```
Variant: {variant_id} | rsID: {rsid}
Chr{chromosome}:{position} {ref}>{alt}
Clinical significance: {clinical_significance} ({review_status})
Source: {source_db}
```

**Payload 过滤字段**：`node_type='Variant'`、`source_db`（ClinVar/GWAS）、`clinical_significance`

---

## 8. 典型查询示例

```cypher
// 找 BRCA1 基因的所有致病变异
MATCH (g:Gene {hgnc_symbol: 'BRCA1'})-[:HAS_VARIANT]->(v:Variant)
WHERE v.clinical_significance = 'Pathogenic'
RETURN v.variant_id, v.rsid, v.chromosome, v.position, v.review_status ORDER BY v.review_status

// 找 GWAS 中与 2 型糖尿病显著关联的变异（p < 5e-8）
MATCH (v:Variant)-[r:ASSOCIATED_WITH]->(d:Disease)
WHERE d.name CONTAINS 'type 2 diabetes' AND r.p_value < 5e-8
RETURN v.rsid, r.p_value, r.odds_ratio ORDER BY r.p_value LIMIT 20

// 找某变异致病的疾病
MATCH (v:Variant {rsid: 'rs28897672'})-[:CAUSES]->(d:Disease)
RETURN v.rsid, d.name, d.term_id

// 找 TP53 基因中同时有 ClinVar Pathogenic 变异和 GWAS 关联的变异
MATCH (g:Gene {hgnc_symbol: 'TP53'})-[:HAS_VARIANT]->(v:Variant)
WHERE v.source_db = 'ClinVar' AND v.clinical_significance = 'Pathogenic'
RETURN v.variant_id, v.rsid, v.chromosome, v.position
```
