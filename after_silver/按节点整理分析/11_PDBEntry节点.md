# PDBEntry 节点

> **节点标签**：`:PDBEntry`
> **主键**：`pdb_id`（4位字母数字，如 `1IEP`）
> **节点数量**：234,434个（与人类蛋白关联的 PDB 结构条目，来自 SIFTS）
> **核心地位**：蛋白三维结构信息节点，连接蛋白序列功能与实验结构数据
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | PDB 银层（`pdb.db` → `pdb_entries` 表 + SIFTS 对齐表）|
| **辅来源（属性补充）** | CovBinderInPDB（`has_covalent_ligand` 属性计算，标注含共价配体的结构）|
| **辅来源（边关系）** | UniProt/SIFTS（HAS_STRUCTURE 入边：蛋白→结构）、TheraSAbDab/SAbDab（HAS_STRUCTURE 入边：抗体→结构）、PDB entry_ligands（HAS_STRUCTURE 入边：化合物→结构，⚠️空表待修复）|

### 已知缺陷

| 缺陷 | 描述 | 优先级 |
|------|------|--------|
| `entry_ligands` 表为空 | PDB 银层中配体表未正确填充，导致 `Compound→PDBEntry` 的 `HAS_STRUCTURE` 边无法建立 | P2 待修复 |
| 影响范围 | 无法通过 PDBEntry 反向查询"某结构中结合了哪些配体" | 中等影响 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `pdb_id` | TEXT **PK** | **PDB** | `pdb_entries.pdb_id` | 主键，4位字母数字，全球唯一（如 1IEP = imatinib-ABL1 复合物）|
| `title` | TEXT | **PDB** | `pdb_entries.title` | 结构条目标题（如 "Crystal structure of the Abl kinase domain..."）|
| `method` | TEXT | **PDB** | `pdb_entries.method` | 实验方法：X-RAY DIFFRACTION / ELECTRON MICROSCOPY / SOLUTION NMR |
| `resolution_a` | FLOAT | **PDB** | `pdb_entries.resolution` | 分辨率（Å），X-ray/EM 有此字段，NMR 为 NULL |
| `deposition_date` | DATE | **PDB** | `pdb_entries.deposition_date` | 结构入库日期 |
| `organism` | TEXT | **PDB** | `pdb_entries.organism` | 结构来源生物体 |
| `has_covalent_ligand` | BOOL | **CovBinderInPDB** | 计算字段（pdb_id 在 cov_modifications 表中有记录）| 是否含共价结合配体 |

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:PDBEntry` | 所有节点默认标签 | V2/V3 |

> **V1 说明**：V1 精简版不建 PDBEntry 节点（PDB 信息暂不纳入）。
> **V3 说明**：V3 均衡版中 PDBEntry 作为轻量节点，仅保留 `pdb_id` + `resolution_a` + `method` 等核心属性，不做全量属性加载。
> **V2 说明**：V2 全量版包含完整属性（title/deposition_date/organism/has_covalent_ligand）。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| — | — | — | — | 终点节点，无出边 | — | — |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `HAS_STRUCTURE` | `Protein` | **UniProt** xref / **PDB** SIFTS | `chain_id`（PDB 链 ID）、`uniprot_start`、`uniprot_end`（序列对齐范围）| ~234,000条（人源蛋白→结构，SIFTS 精确对齐）| V2/V3 |
| `HAS_STRUCTURE` | `Antibody` | **SAbDab** | `source_db='SAbDab'`, `heavy_chain`, `light_chain` | ~8,723条（SAbDab 抗体结构）| V2/V3 |
| `HAS_STRUCTURE` | `Compound` | **PDB** | `entry_ligands`（⚠️ 空表，P2 待修复）| **0（当前空表，无法建立此边）** | V2/V3（待修）|

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `pdb_id` | 主键 | UniProt `xrefs` WHERE db_name=`PDB`（粗对齐）、SIFTS `chain_uniprot`（精确对齐）、SAbDab `sabdab_pdb`、CovBinderInPDB `pdb_id` | ⭐⭐⭐⭐⭐ 精确，PDB ID 全球唯一 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/pdb/外挂向量库笔记.md`

**文本字段优先级**：

```
1. title          ← PDB entries.title（结构描述，最核心）
2. method         ← 实验方法（X-RAY/EM/NMR 标识）
3. organism       ← 来源生物体
```

**文本模板**：

```
PDB: {pdb_id}
{title}
Method: {method} | Resolution: {resolution_a} Å | Deposited: {deposition_date}
Organism: {organism}
```

**Payload 过滤字段**：`node_type='PDBEntry'`、`method`（X-RAY/ELECTRON MICROSCOPY/NMR）、`has_covalent_ligand`、`resolution_a`

---

## 8. 典型查询示例

```cypher
// 找 ABL1 蛋白的所有高分辨率 X 射线晶体结构（分辨率 < 2Å）
MATCH (p:Protein {gene_name: 'ABL1'})-[r:HAS_STRUCTURE]->(pdb:PDBEntry)
WHERE pdb.method = 'X-RAY DIFFRACTION' AND pdb.resolution_a < 2.0
RETURN pdb.pdb_id, pdb.title, pdb.resolution_a ORDER BY pdb.resolution_a

// 找含共价配体的蛋白质结构
MATCH (p:Protein)-[:HAS_STRUCTURE]->(pdb:PDBEntry)
WHERE pdb.has_covalent_ligand = true AND p.organism = 'Homo sapiens'
RETURN p.gene_name, pdb.pdb_id, pdb.title LIMIT 30

// 找 HER2 抗体的所有已解析结构
MATCH (ab:Antibody)-[:TARGETS]->(p:Protein {gene_name: 'ERBB2'})
MATCH (ab)-[:HAS_STRUCTURE]->(pdb:PDBEntry)
RETURN ab.name, pdb.pdb_id, pdb.resolution_a, pdb.method ORDER BY pdb.resolution_a

// 找近 5 年（2021 年后）沉积的冷冻电镜结构
MATCH (p:Protein)-[:HAS_STRUCTURE]->(pdb:PDBEntry)
WHERE pdb.method = 'ELECTRON MICROSCOPY' AND pdb.deposition_date >= date('2021-01-01')
AND p.organism = 'Homo sapiens'
RETURN p.gene_name, pdb.pdb_id, pdb.resolution_a, pdb.deposition_date ORDER BY pdb.deposition_date DESC LIMIT 30
```
