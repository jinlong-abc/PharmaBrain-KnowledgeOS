# Gene 节点

> **节点标签**：`:Gene`
> **主键**：`ensembl_gene_id`（Ensembl Gene ID，如 `ENSG00000146648`）
> **节点数量**：~2万（人类蛋白编码基因，与 UniProt 有对应的）
> **核心地位**：变异-基因-蛋白轴的桥接节点，ClinVar/GWAS/DepMap 的接驳锚点
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | UniProt xrefs（Ensembl 交叉引用）+ HGNC gene_name |
| **辅来源（属性补充）** | ClinVar `gene_id`（Entrez ID）、GWAS `mapped_gene`（基因符号）、DepMap gene symbols |
| **辅来源（边关系）** | ClinVar（HAS_VARIANT 边）、GWAS Catalog（HAS_VARIANT 边）、Open Targets（ASSOCIATED_WITH 边）、DepMap（HAS_DEPENDENCY 入边）|

### 独立 Gene 节点的必要性

| 理由 | 说明 |
|------|------|
| ClinVar 接驳 | ClinVar 变异以 `gene_id`（Entrez）为单位，而非蛋白 UniProt |
| GWAS 接驳 | GWAS 关联到 `mapped_gene`（基因符号），无法直接对应到蛋白 isoform |
| DepMap 接驳 | DepMap 依赖性评分以基因为单位，同一基因的所有 isoform 合并计算 |
| 遍历方向 | 若仅用 `Protein.gene_name` 属性，无法从 Gene 方向遍历上述三库的关系 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `ensembl_gene_id` | TEXT **PK** | **UniProt** / **ClinVar** | `xrefs` WHERE db_name=`Ensembl` | 主键，Ensembl 基因 ID（如 ENSG00000146648）|
| `hgnc_symbol` | TEXT | **UniProt** / **HGNC** | `proteins.gene_name` | HGNC 基因符号（如 EGFR），GWAS/DepMap 接驳用 |
| `entrez_id` | TEXT | **ClinVar** / **UniProt** | `gene_id` / `xrefs` WHERE db_name=`GeneID` | NCBI Gene ID，ClinVar 接驳的核心 ID |

### 2.2 说明

Gene 节点属性刻意保持轻量——基因本身的功能描述、序列信息等均由 Protein 节点承载，Gene 节点的价值在于作为变异/依赖性数据的接驳桥梁。功能文本通过 `ENCODES` 边间接从 Protein 节点获取。

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:Gene` | 所有节点默认标签 | V2/V3 |

> **V1 说明**：V1 精简版中 Gene 不建独立节点，基因名作为 Protein 节点的 `gene_name` 属性存储。
> **V2/V3 说明**：V2 和 V3 均建独立 Gene 节点，以支持 ClinVar/GWAS/DepMap 的完整遍历路径。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `ENCODES` | `Protein` | **UniProt** | `xrefs` WHERE db_name=`Ensembl` | `is_canonical`（是否规范 isoform）| ~2万条（1:1 为主）| V2/V3 |
| `HAS_VARIANT` | `Variant` | **ClinVar** | `variant_summary`（gene_id 字段）| `source_db='ClinVar'` | ~百万级（含全部临床意义）| V2/V3 |
| `HAS_VARIANT` | `Variant` | **GWAS Catalog** | `gwas_associations`（mapped_gene 字段）| `source_db='GWAS'`, `p_value` | ~5万条（显著关联）| V2/V3 |
| `ASSOCIATED_WITH` | `Disease` | **Open Targets** | `gene_disease_associations` | `overall_score`, `genetic_score`, `literature_score` | ~百万条（score≥0.1）| V2/V3 |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `HAS_DEPENDENCY` | `CellLine` | **DepMap** | `gene_effect`（CRISPR knock-out 效应值）| ~数百万条（gene_effect≤-0.5 为显著依赖）| V2 only |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `ensembl_gene_id` | 主键 | UniProt xrefs（建节点来源）、Open Targets `target_id`、ClinVar xref | ⭐⭐⭐⭐⭐ 精确，最高可信度 |
| `hgnc_symbol` | 属性 | GWAS `mapped_gene`、DepMap `gene_effect.gene_symbol`、KEGG `pathway_genes.gene_name` | ⭐⭐⭐⭐ 基本可靠，少量命名差异（基因改名/别名问题）|
| `entrez_id` | 属性 | ClinVar `variant_summary.gene_id`、UniProt xrefs WHERE db_name=`GeneID` | ⭐⭐⭐⭐⭐ 精确，ClinVar 原生 ID |

---

## 7. 向量库文本化策略（汇总）

> Gene 节点本身文本信息稀少，向量化主要依赖通过 `ENCODES` 边关联的 Protein 节点的 `function_text`。
> Gene 节点不单独建向量索引，语义查询通过 Protein 节点实现。
> 参考：`../银层数据整理分析/uniprot/外挂向量库笔记.md`

**文本模板**（若需单独索引时）：

```
Gene: {hgnc_symbol} | Ensembl: {ensembl_gene_id} | Entrez: {entrez_id}
```

**Payload 过滤字段**：`node_type='Gene'`、`hgnc_symbol`（当作为辅助 payload 附属于 Protein 向量时）

---

## 8. 典型查询示例

```cypher
// 找 TP53 基因编码的蛋白
MATCH (g:Gene {hgnc_symbol: 'TP53'})-[:ENCODES]->(p:Protein)
RETURN g.ensembl_gene_id, p.uniprot_id, p.protein_name

// 找 EGFR 基因的致病变异
MATCH (g:Gene {hgnc_symbol: 'EGFR'})-[:HAS_VARIANT]->(v:Variant)
WHERE v.clinical_significance CONTAINS 'Pathogenic'
RETURN v.variant_id, v.rsid, v.chromosome, v.position, v.clinical_significance

// 找与乳腺癌相关的基因（Open Targets 分数 >= 0.5）
MATCH (g:Gene)-[r:ASSOCIATED_WITH]->(d:Disease)
WHERE d.name CONTAINS 'breast cancer' AND r.overall_score >= 0.5
RETURN g.hgnc_symbol, r.overall_score ORDER BY r.overall_score DESC LIMIT 20

// 找在乳腺癌细胞系中有 CRISPR 依赖性的基因
MATCH (cl:CellLine)-[r:HAS_DEPENDENCY]->(g:Gene)
WHERE cl.primary_disease = 'Breast Cancer' AND r.gene_effect <= -0.5
RETURN g.hgnc_symbol, avg(r.gene_effect) AS avg_effect ORDER BY avg_effect LIMIT 20
```
