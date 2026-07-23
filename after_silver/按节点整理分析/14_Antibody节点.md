# Antibody 节点

> **节点标签**：`:Antibody`
> **主键**：`antibody_id`（TheraSAbDab ab_id 或 SAbDab pdb_id+chain 组合）
> **节点数量**：TheraSAbDab ~2,200治疗性抗体 + SAbDab ~14,000结构库抗体
> **核心地位**：治疗性抗体模态节点，ADC 的抗体组分来源，连接靶点-疾病-结构数据
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | TheraSAbDab（`therasabdab.db` 银层，~2,200治疗性抗体）+ SAbDab（`sabdab.db` 银层，~14,000抗体结构）|
| **辅来源（属性补充）** | DrugBank（已批准抗体的详细描述，通过 drugbank_id 接驳）|
| **辅来源（边关系）** | Protein（TARGETS 出边：抗体→靶点蛋白）、Disease（HAS_INDICATION 出边：抗体→适应症）、GermlineGene（USES_GERMLINE 出边：抗体→胚系基因）、PDBEntry（HAS_STRUCTURE 出边：抗体→结构）、ADC（COMPOSED_OF 入边：ADC→抗体）|

### 两大抗体数据库对比

| 维度 | TheraSAbDab | SAbDab |
|------|------------|--------|
| 定位 | 治疗性抗体数据库 | 结构抗体数据库（含所有已解析结构）|
| 数量 | ~2,200条 | ~14,000条（包含研究/诊断用抗体）|
| 靶点信息 | targets 表（**89% uniprot_id NULL**）| affinities 表（活性数据，**单位是 M 需×1e9 转 nM**）|
| 结构信息 | 部分（通过 SAbDab 关联）| 完整（pdb_id 直接关联）|
| 适应症 | 有 conditions_approved 字段（**含 "na" 字符串需过滤**）| 无 |
| 序列信息 | 部分 | 重链/轻链序列完整 |

### 已知数据质量问题

| 问题 | 描述 | 影响 |
|------|------|------|
| TheraSAbDab targets.uniprot_id | 89% NULL | `Antibody→TARGETS→Protein` 边大量缺失，需补全策略 |
| SAbDab affinities.affinity_nm | 实际存储单位是 M（摩尔），需乘以 1e9 转换为 nM | 活性数据若不转换直接使用会差 9 个数量级 |
| conditions_approved 字段 | 含 "na" 字符串（非 NULL），需显式过滤 | 适应症数据解析时需 `WHERE conditions_approved <> 'na'` |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `antibody_id` | TEXT **PK** | **TheraSAbDab** / **SAbDab** | `therasabdab.ab_id` / `sabdab.pdb_id+chain` | 主键，TheraSAbDab 内部 ID 或 SAbDab PDB+链标识 |
| `name` | TEXT | **TheraSAbDab** | `antibodies.name` | 抗体名称（如 trastuzumab）|
| `inn` | TEXT | **TheraSAbDab** | `antibodies.inn` | 国际非专利名（INN，-mab/-zumab/-ximab 等命名规范）|
| `antibody_type` | TEXT | **TheraSAbDab** | `antibodies.antibody_type` | monoclonal / bispecific / nanobody / ADC 等 |

### 2.2 可变区/序列属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `heavy_chain_isotype` | TEXT | **TheraSAbDab** / **SAbDab** | `antibodies.heavy_chain_isotype` | 重链同型（IgG1/IgG2/IgG4/IgA/IgM 等）|
| `heavy_v_gene` | TEXT | **SAbDab** | `sabdab_antibodies.vh_or_vhh` | 重链 V 基因家族（如 IGHV3-23，SAbDab→IMGT 接驳键）|
| `light_v_gene` | TEXT | **SAbDab** | `sabdab_antibodies.vl` | 轻链 V 基因家族 |
| `vhh` | BOOL | **TheraSAbDab** / **SAbDab** | `antibodies.vhh` | 是否为纳米抗体（VHH 单域抗体，骆驼科来源）|

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:Antibody` | 所有节点默认标签 | V2/V3 |

> **V1 说明**：V1 精简版中抗体以 `Compound:Antibody` 多标签形式存在，不建独立节点类型。
> **V2/V3 说明**：V2 和 V3 均建独立 Antibody 节点，支持抗体-靶点-胚系基因-结构的完整多跳查询路径，也支持 ADC 的 `COMPOSED_OF` 关系。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `TARGETS` | `Protein` | **TheraSAbDab** | `targets`（⚠️ uniprot_id 89% NULL）| `affinity_nm`（TheraSAbDab 活性）、`source_db='TheraSAbDab'` | ~数千条（受 NULL 限制）| V2/V3 |
| `TARGETS` | `Protein` | **SAbDab** | `affinities`（⚠️ 单位是 M，需×1e9）| `affinity_nm`（×1e9后）、`affinity_type`、`source_db='SAbDab'` | 结构抗体抗原对 | V2/V3 |
| `HAS_INDICATION` | `Disease` | **TheraSAbDab** | `conditions_approved`（过滤 "na"）| `source_db='TheraSAbDab'` | ~数千条（治疗性抗体适应症）| V2/V3 |
| `USES_GERMLINE` | `GermlineGene` | **SAbDab** → **IMGT** | `sabdab_antibodies.vh_or_vhh` / `vl`（通过 gene_family 家族级匹配）| `chain_type`（IGH/IGK/IGL）、`source_db='SAbDab'` | ~数万条（家族级对应，一条抗体→多个等位基因候选）| V2 only（P2 优先级）|
| `HAS_STRUCTURE` | `PDBEntry` | **SAbDab** | `sabdab_pdb`（PDB ID 直接对应）| `heavy_chain`, `light_chain`, `source_db='SAbDab'` | ~8,723条 | V2/V3 |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `COMPOSED_OF` | `ADC` | **ADCdb** | `source_db='ADCdb'`（⚠️ FK 多为 NULL，降级文本匹配）| 部分（ADCdb antibody FK 缺失严重）| V2 only |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `antibody_id`（TheraSAbDab ab_id）| 主键 | TheraSAbDab 内部表连接 | ⭐⭐⭐⭐⭐ 精确（TheraSAbDab 内部）|
| `name` / `inn` | 属性 | ADCdb `adcdb_antibodies.antibody_name`（文本降级匹配）| ⭐⭐⭐ 名称匹配有歧义，INN 标准化后较可靠 |
| `heavy_v_gene` / `light_v_gene` | 属性 | IMGT `alleles.gene_family`（SAbDab→IMGT 接驳键，家族级匹配）| ⭐⭐⭐ 家族级精度（如 IGHV3-23），非等位基因级精确对应 |
| pdb_id（通过 HAS_STRUCTURE）| 关系键 | PDB/SAbDab（结构对应）| ⭐⭐⭐⭐⭐ 精确 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/therasabdab/外挂向量库笔记.md`、`../银层数据整理分析/sabdab/外挂向量库笔记.md`

**文本字段优先级**：

```
1. name              ← TheraSAbDab antibodies.name（抗体名称）
2. antibody_type     ← 抗体类型（monoclonal/bispecific 等）
3. heavy_chain_isotype  ← 同型信息
4. inn               ← 国际非专利名
```

**文本模板**：

```
{name} ({antibody_id})
INN: {inn} | Type: {antibody_type} | Isotype: {heavy_chain_isotype}
VH: {heavy_v_gene} | VL: {light_v_gene}
```

**Payload 过滤字段**：`node_type='Antibody'`、`antibody_type`、`heavy_chain_isotype`、`vhh`

---

## 8. 典型查询示例

```cypher
// 找所有靶向 HER2（ERBB2）的治疗性抗体
MATCH (ab:Antibody)-[:TARGETS]->(p:Protein {gene_name: 'ERBB2'})
RETURN ab.name, ab.inn, ab.antibody_type, ab.heavy_chain_isotype

// 找 trastuzumab 的已批准适应症
MATCH (ab:Antibody {name: 'trastuzumab'})-[:HAS_INDICATION]->(d:Disease)
RETURN d.name, d.term_id

// 找使用 IGHV3-23 胚系基因的治疗性抗体
MATCH (ab:Antibody)-[:USES_GERMLINE]->(gg:GermlineGene)
WHERE gg.gene_family = 'IGHV3'
RETURN ab.name, gg.allele, gg.gene_family ORDER BY ab.name

// 找双特异性抗体及其靶向的蛋白对
MATCH (ab:Antibody {antibody_type: 'bispecific'})-[:TARGETS]->(p:Protein)
RETURN ab.name, collect(p.gene_name) AS targets
```
