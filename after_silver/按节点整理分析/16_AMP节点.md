# AMP 节点

> **节点标签**：`:AMP`（独立节点）；V3 中有 UniProt 的 AMP 合并为 `:Protein:AMP` 多标签节点
> **主键**：`dramp_id`（如 `DRAMP00001`）
> **节点数量**：590条（DRAMP 3.0 银层实际数量，非~3万，为精选高质量 AMP）
> **核心地位**：抗菌肽独立模态节点，覆盖大量无 UniProt 收录的短肽天然产物
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | DRAMP 3.0（`dramp.db` 银层，`dramp_peptides` 表，590条精选抗菌肽）|
| **辅来源（属性补充）** | UniProt（部分 AMP 有对应 UniProt Accession，用于 `ENCODED_BY` 边）|
| **辅来源（边关系）** | Protein（ENCODED_BY 出边：AMP→对应 UniProt 蛋白，~284条有 UniProt 的 AMP）|

### AMP 独立节点的理由

| 理由 | 说明 |
|------|------|
| 序列特性 | AMP 多为短肽（平均长度 ~25.7 aa），与常规蛋白序列特征截然不同 |
| 来源多样 | 天然来源（细菌/植物/动物毒液等）或合成，大部分无 UniProt 收录 |
| 查询路径不同 | AMP 的查询聚焦于活性类型（抗菌/抗病毒/抗真菌）、来源生物体、溶血活性等，与蛋白查询路径差异大 |
| 节点合并策略 | 仅有 UniProt 对应的 AMP（~284条）在 V3 中合并为 `:Protein:AMP` 双标签节点；无 UniProt 的 AMP 保持独立 `:AMP` 节点 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `dramp_id` | TEXT **PK** | **DRAMP** | `dramp_peptides.dramp_id` | 主键，DRAMP 内部 ID（DRAMP00001 格式）|
| `name` | TEXT | **DRAMP** | `dramp_peptides.peptide_name` | AMP 名称（如 "Defensin-1"）|
| `sequence` | TEXT | **DRAMP** | `dramp_peptides.sequence` | 氨基酸序列（单字母码，平均约 25.7 aa）|
| `length` | INT | **DRAMP** | `dramp_peptides.length` | 序列长度（aa）|
| `source_organism` | TEXT | **DRAMP** | `dramp_peptides.source_organism` | 来源生物体（如 Homo sapiens / Bombyx mori 等）|

### 2.2 生物活性属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `activity_types` | TEXT | **DRAMP** | `dramp_activities.activity_type`（多值聚合，; 分隔）| 活性类型（Antibacterial / Antiviral / Antifungal / Anticancer / Antiparasitic 等，多值）|
| `linear_cyclic` | TEXT | **DRAMP** | `dramp_peptides.structure_type` | 线性/环状结构（Linear/Cyclic）|
| `hemolytic_activity` | TEXT | **DRAMP** | `dramp_peptides.hemolytic_activity` | 溶血活性（Non-hemolytic/Hemolytic/Low hemolytic）|
| `half_life` | TEXT | **DRAMP** | `dramp_peptides.half_life` | 半衰期（约 110条有此字段，其余 NULL）|

### 2.3 UniProt 接驳属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `uniprot_id` | TEXT | **DRAMP** | `dramp_peptides.uniprot_id`（部分有）| UniProt Accession（~284条有，是 ENCODED_BY 边的接驳键）|

---

## 3. 节点标签

| 标签 | 来源数据库 | 条件 | 版本 |
|------|-----------|------|------|
| `:AMP` | **DRAMP** | 无 UniProt 对应的 DRAMP 记录（独立 AMP 节点）| V2 only（独立节点）|
| `:Protein:AMP` | **UniProt** + **DRAMP** | 有 UniProt 对应的 AMP（~284条），在 Protein 节点上添加 `:AMP` 标签 | V2/V3（双标签，附属于 Protein）|

> **版本策略说明**：
> - **V2 全量版**：所有 590条 DRAMP 记录均建独立 `:AMP` 节点，有 UniProt 的 AMP 同时建 `ENCODED_BY` 边指向 Protein 节点
> - **V3 均衡版**：有 UniProt 的 ~284条 AMP 不建独立节点，直接在对应 Protein 节点上添加 `:AMP` 标签（多标签机制）；无 UniProt 的 ~306条 AMP 仍建独立 `:AMP` 节点
> - **V1 精简版**：有 UniProt 的 AMP 作为 Protein 节点的 `:AMP` 标签，无 UniProt 的 AMP 不入库

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `ENCODED_BY` | `Protein` | **DRAMP** → **UniProt** | `dramp_peptides.uniprot_id`（接驳键）| — | ~284条（有 UniProt 的 AMP）| V2 only（V3 合并后无此边）|

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| — | — | — | 无入边，AMP 为图中的起点节点（或通过 ENCODED_BY 边与 Protein 连接）| — | — |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `dramp_id` | 主键 | DRAMP 3.0 内部表 | ⭐⭐⭐⭐⭐ 精确（DRAMP 内部）|
| `uniprot_id` | 属性 | UniProt `proteins.accession`（建 ENCODED_BY 边的接驳键）| ⭐⭐⭐⭐⭐ 精确（仅 ~284条有此字段）|

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/dramp/外挂向量库笔记.md`

**文本字段优先级**：

```
1. name              ← DRAMP peptide_name（AMP 名称）
2. activity_types    ← 活性类型（Antibacterial/Antiviral 等，多值）
3. source_organism   ← 来源生物体
4. sequence          ← 氨基酸序列（可作为序列向量单独建索引）
```

**文本模板**：

```
{name} ({dramp_id})
Source: {source_organism} | Length: {length} aa | Structure: {linear_cyclic}
Activity: {activity_types}
Hemolytic: {hemolytic_activity}
Sequence: {sequence}
```

**Payload 过滤字段**：`node_type='AMP'`、`activity_types`、`source_organism`、`hemolytic_activity`、`linear_cyclic`

---

## 8. 典型查询示例

```cypher
// 找所有具有抗菌和抗病毒双活性的 AMP
MATCH (a:AMP)
WHERE a.activity_types CONTAINS 'Antibacterial' AND a.activity_types CONTAINS 'Antiviral'
RETURN a.name, a.dramp_id, a.activity_types, a.source_organism

// 找非溶血性的抗菌肽（安全性更好）
MATCH (a:AMP)
WHERE a.hemolytic_activity = 'Non-hemolytic' AND a.activity_types CONTAINS 'Antibacterial'
RETURN a.name, a.sequence, a.length ORDER BY a.length

// 找有 UniProt 对应的 AMP 及其编码蛋白
MATCH (a:AMP)-[:ENCODED_BY]->(p:Protein)
RETURN a.name, a.dramp_id, p.uniprot_id, p.gene_name, a.activity_types

// V3 中查找同时是 AMP 的蛋白
MATCH (p:Protein:AMP)
WHERE p.organism = 'Homo sapiens'
RETURN p.gene_name, p.uniprot_id, p.protein_name LIMIT 30
```
