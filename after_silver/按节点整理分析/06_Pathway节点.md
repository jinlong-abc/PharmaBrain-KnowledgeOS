# Pathway 节点

> **节点标签**：`:Pathway`
> **主键**：`pathway_id`（KEGG 格式如 `hsa05210`；Reactome 格式如 `R-HSA-109581`）
> **节点数量**：KEGG 370条 + Reactome 2,848条，合计约 3,218条
> **核心地位**：蛋白功能语境注释的通路载体，支持通路层级遍历和富集分析
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | KEGG（`kegg.db` 银层，370条人类通路 hsa*）+ Reactome（`reactome.db` 银层，2,848条）|
| **辅来源（属性补充）** | 无，通路来源数据库自包含 |
| **辅来源（边关系）** | UniProt（PARTICIPATES_IN 入边：蛋白→Reactome 通路）、KEGG（PARTICIPATES_IN 入边：蛋白→KEGG 通路）、Reactome 层级（IS_A 出边）|

### 两大通路数据库对比

| 维度 | KEGG | Reactome |
|------|------|---------|
| 通路数量（人类）| 370 | 2,848 |
| 主键格式 | `hsa05210`（物种前缀 + 5位数字）| `R-HSA-xxxxxxx`（物种前缀 + 数字）|
| 层级结构 | 扁平（无多层 IS_A）| 深层级（父子通路 IS_A 边）|
| 与 UniProt 接驳 | 通过 gene_name（KEGG pathway_genes）| 通过 UniProt xrefs（Reactome 交叉引用）|
| 覆盖特点 | 新陈代谢/信号转导为主 | 分子机制细粒度最强 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `pathway_id` | TEXT **PK** | **KEGG** / **Reactome** | `pathways.pathway_id` | 主键，含数据库前缀区分两库 |
| `name` | TEXT | **KEGG** / **Reactome** | `pathways.name` | 通路名称（如 "Signaling by EGFR"），100% 填充 |
| `source` | TEXT | 计算字段 | — | KEGG / Reactome，来源数据库标识 |
| `description` | TEXT | **Reactome** | `pathways.description` | 通路描述文本（KEGG 较少此字段；Reactome 较完整）|
| `parent_id` | TEXT | **Reactome** | `pathway_hierarchy.parent_id` | 父通路 ID（仅 Reactome 有多层层级）|

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:Pathway` | 所有节点默认标签 | V2/V3 |

> **V1 说明**：V1 精简版中 Pathway 不建独立节点，通路 ID 作为 Protein 节点的 `pathways[]` 数组属性存储。
> **V2/V3 说明**：V2 和 V3 均建独立 Pathway 节点，支持通路层级遍历（Reactome IS_A 边）和通路-蛋白双向查询。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `IS_A` | `Pathway` | **Reactome** | `pathway_hierarchy`（父子层级关系）| `relation_type='is_a'` | ~数万条（Reactome 多层层级）| V2/V3 |

> **KEGG 说明**：KEGG 370条人类通路无多层 IS_A 层级关系，仅有扁平的通路分类（Maps/Brite 层），不单独建 IS_A 边。

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `PARTICIPATES_IN` | `Protein` | **UniProt**（Reactome xref）| `source_db='Reactome'` | ~12,000条（UniProt→Reactome 交叉引用）| V2/V3 |
| `PARTICIPATES_IN` | `Protein` | **KEGG** | `source_db='KEGG'`，通过 gene_name 接驳 | ~数万条（KEGG pathway_genes 表）| V2/V3 |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `pathway_id`（Reactome R-HSA-*）| 主键 | UniProt `xrefs` WHERE db_name=`Reactome`、Reactome 层级表 | ⭐⭐⭐⭐⭐ 精确，UniProt 直接引用 Reactome ID |
| `pathway_id`（KEGG hsa*）| 主键 | KEGG `pathway_genes`（通过 gene_name 接驳 Protein）| ⭐⭐⭐⭐ 基本可靠，gene_name 偶有命名差异 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/kegg/外挂向量库笔记.md`、`../银层数据整理分析/reactome/外挂向量库笔记.md`

**文本字段优先级**：

```
1. description    ← Reactome pathways.description（Reactome 有详细描述）
2. name           ← KEGG/Reactome pathways.name（通路名称）
```

**文本模板**：

```
{name} ({pathway_id})
Source: {source}
{description}
```

**Payload 过滤字段**：`node_type='Pathway'`、`source`（KEGG/Reactome）

---

## 8. 典型查询示例

```cypher
// 找 EGFR 蛋白参与的所有通路
MATCH (p:Protein {gene_name: 'EGFR'})-[r:PARTICIPATES_IN]->(pw:Pathway)
RETURN pw.pathway_id, pw.name, pw.source ORDER BY pw.source

// 找 Reactome "Signaling by EGFR" 通路的所有子通路（向下遍历 2 层）
MATCH (child:Pathway)-[:IS_A*1..2]->(parent:Pathway)
WHERE parent.name = 'Signaling by EGFR'
RETURN child.pathway_id, child.name

// 找参与细胞凋亡通路的蛋白，并找这些蛋白的抑制剂
MATCH (c:Compound)-[r:TARGETS]->(p:Protein)-[:PARTICIPATES_IN]->(pw:Pathway)
WHERE pw.name CONTAINS 'apoptosis' AND c.max_phase >= 3
RETURN c.pref_name, p.gene_name, pw.name, r.pchembl_value ORDER BY r.pchembl_value DESC LIMIT 20

// 统计每条 KEGG 通路覆盖的蛋白数量
MATCH (p:Protein)-[:PARTICIPATES_IN]->(pw:Pathway)
WHERE pw.source = 'KEGG' AND p.organism = 'Homo sapiens'
RETURN pw.name, count(p) AS protein_count ORDER BY protein_count DESC LIMIT 20
```
