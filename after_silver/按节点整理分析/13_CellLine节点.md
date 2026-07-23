# CellLine 节点

> **节点标签**：`:CellLine`
> **主键**：`depmap_id`（如 `ACH-000001`）
> **节点数量**：1,907总量；排除 133 Non-Cancerous → 1,774癌细胞系
> **核心地位**：功能基因组学节点，载录 DepMap CRISPR 筛选的基因依赖性数据
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | DepMap（`depmap.db` 银层，`cell_lines` 表 + `gene_effect` CRISPR 评分）|
| **辅来源（属性补充）** | 无（DepMap 自包含细胞系元数据）|
| **辅来源（边关系）** | Gene（HAS_DEPENDENCY 出边：细胞系→必需基因，基于 CRISPR 敲除效应值）|

### 入库筛选策略

| 筛选条件 | 说明 | 结果 |
|---------|------|------|
| 全量 DepMap | 包含癌症和正常细胞系 | 1,907条 |
| 排除 Non-Cancerous | 过滤 `is_cancer=false` 的正常细胞系 133条 | **1,774条（入库癌细胞系）** |
| HAS_DEPENDENCY 边筛选 | `gene_effect ≤ -0.5`（显著 CRISPR 依赖性阈值）| ~数百万条边（预过滤）|

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `depmap_id` | TEXT **PK** | **DepMap** | `cell_lines.depmap_id` | 主键，DepMap 细胞系唯一 ID（ACH-xxxxxx）|
| `cell_line_name` | TEXT | **DepMap** | `cell_lines.stripped_cell_line_name` | 细胞系名称（如 MCF7、HeLa）|
| `primary_disease` | TEXT | **DepMap** | `cell_lines.primary_disease` | 癌症类型（如 Breast Cancer、Lung Cancer）|
| `lineage` | TEXT | **DepMap** | `cell_lines.lineage` | 组织谱系（如 Breast、Lung、Blood）|
| `is_cancer` | BOOL | **DepMap** | `cell_lines.disease_subtype` 计算字段 | 是否为癌症细胞系（入库时已过滤 false 值）|
| `msi_status` | TEXT | **DepMap** | `cell_lines.msi_status` | 微卫星不稳定性状态（**100% NULL，当前不可用**）|

### 2.2 已知数据质量问题

| 字段 | 问题描述 | 影响 |
|------|---------|------|
| `msi_status` | 100% NULL，DepMap 银层中未填充此字段 | 无法按 MSI 状态过滤细胞系，该字段暂不可用 |

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:CellLine` | 所有节点默认标签 | V2 only |

> **V2 only 说明**：CellLine 作为独立节点仅存在于 V2 全量版。
> **V3 说明**：V3 均衡版不建 CellLine 节点，DepMap 数据作为独立子图处理，不纳入主 KG。
> **V1 说明**：V1 精简版不建 CellLine 节点。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `HAS_DEPENDENCY` | `Gene` | **DepMap** | `gene_effect`（CRISPR Avana 2024 数据集）| `gene_effect`（越负越依赖，≤-0.5 为显著依赖）| ~数百万条（1774细胞系 × 显著依赖基因）| V2 only |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| — | — | — | 无入边，CellLine 为图中的起点节点 | — | — |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `depmap_id` | 主键 | DepMap `gene_effect.depmap_id`（CRISPR 数据矩阵的行索引）| ⭐⭐⭐⭐⭐ 精确，DepMap 内部稳定 ID |
| `cell_line_name` | 属性 | CCLE（DepMap 细胞系名称标准，与 CCLE 一致）| ⭐⭐⭐⭐ 基本可靠，部分细胞系有多个别名 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/depmap/外挂向量库笔记.md`

**文本字段优先级**：

```
1. cell_line_name    ← DepMap cell_lines.stripped_cell_line_name（细胞系名称）
2. primary_disease   ← 癌症类型（向量化关键字段）
3. lineage           ← 组织谱系
```

**文本模板**：

```
Cell Line: {cell_line_name} ({depmap_id})
Disease: {primary_disease} | Lineage: {lineage}
Cancer: {is_cancer}
```

**Payload 过滤字段**：`node_type='CellLine'`、`primary_disease`、`lineage`、`is_cancer`

---

## 8. 典型查询示例

```cypher
// 找在乳腺癌细胞系中有显著 CRISPR 依赖性的基因（前 20）
MATCH (cl:CellLine)-[r:HAS_DEPENDENCY]->(g:Gene)
WHERE cl.primary_disease = 'Breast Cancer'
RETURN g.hgnc_symbol, avg(r.gene_effect) AS avg_effect, count(cl) AS cell_line_count
ORDER BY avg_effect ASC LIMIT 20

// 找 MCF7 细胞系的所有必需基因
MATCH (cl:CellLine {cell_line_name: 'MCF7'})-[r:HAS_DEPENDENCY]->(g:Gene)
WHERE r.gene_effect <= -1.0
RETURN g.hgnc_symbol, r.gene_effect ORDER BY r.gene_effect ASC LIMIT 30

// 找某基因（如 KRAS）在哪些癌症类型中有最强依赖性
MATCH (cl:CellLine)-[r:HAS_DEPENDENCY]->(g:Gene {hgnc_symbol: 'KRAS'})
RETURN cl.primary_disease, avg(r.gene_effect) AS avg_effect, count(cl) AS n_cell_lines
ORDER BY avg_effect ASC

// 找肺癌细胞系中有依赖性的基因，以及针对这些基因的上市药物
MATCH (cl:CellLine)-[r:HAS_DEPENDENCY]->(g:Gene)-[:ENCODES]->(p:Protein)<-[:TARGETS]-(c:Compound)
WHERE cl.primary_disease = 'Lung Cancer' AND c.max_phase = 4
RETURN g.hgnc_symbol, c.pref_name, avg(r.gene_effect) AS avg_dependency
ORDER BY avg_dependency ASC LIMIT 20
```
