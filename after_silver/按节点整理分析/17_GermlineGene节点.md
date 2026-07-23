# GermlineGene 节点

> **节点标签**：`:GermlineGene`
> **主键**：`allele`（IMGT 等位基因名，如 `IGHV3-23*01`）
> **节点数量**：801条（IGH 522 / IGK 142 / IGL 137，涵盖 V/D/J 区所有等位基因）
> **核心地位**：抗体胚系基因的标准参考节点，支持抗体可变区人源化分析
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | IMGT（`imgt.db` 银层，IMGT/GENE-DB 人类免疫球蛋白胚系基因数据库）|
| **辅来源（属性补充）** | 无，IMGT 数据自包含 |
| **辅来源（边关系）** | Antibody（USES_GERMLINE 入边：SAbDab 抗体→IMGT 胚系基因，家族级匹配）|

### IMGT 数据完整度

| 统计项 | 数值 | 说明 |
|--------|------|------|
| 总等位基因数 | **801条** | IGH 522 + IGK 142 + IGL 137 |
| NULL 字段数 | **0** | 全部字段 100% 完整，数据质量最高 |
| 功能状态分布 | F（Functional）/ ORF（Open Reading Frame）/ P（Pseudogene）| 三种功能状态 |

### IMGT 命名规范

| 命名层级 | 示例 | 说明 |
|---------|------|------|
| 等位基因（allele）| `IGHV3-23*01` | 主键，最细粒度，包含 \*后的等位基因编号 |
| 基因（gene）| `IGHV3-23` | 去掉等位基因后缀，一个基因可有多个等位基因 |
| 基因家族（gene_family）| `IGHV3` | SAbDab 的接驳精度（家族级，非等位基因级）|
| 链类型 | IGH / IGK / IGL | 重链 / κ轻链 / λ轻链 |
| 区域类型 | V / D / J | 可变区 / 多样性区 / 连接区 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `allele` | TEXT **PK** | **IMGT** | `alleles.allele` | 主键，IMGT 标准等位基因名（如 IGHV3-23*01）|
| `gene` | TEXT | **IMGT** | `alleles.gene` | 基因名（去掉等位基因后缀，如 IGHV3-23）|
| `gene_family` | TEXT | **IMGT** | `alleles.gene_family` | 基因家族（如 IGHV3），**SAbDab 接驳键**（SAbDab 只标注到家族级）|
| `chain_type` | TEXT | **IMGT** | `alleles.chain_type` | 链类型：IGH（重链）/ IGK（κ轻链）/ IGL（λ轻链）|
| `region_type` | TEXT | **IMGT** | `alleles.region_type` | 区域类型：V（可变区）/ D（多样性区）/ J（连接区）|
| `functionality` | TEXT | **IMGT** | `alleles.functionality` | 功能状态：F（Functional）/ ORF（Open Reading Frame）/ P（Pseudogene）|
| `sequence` | TEXT | **IMGT** | `alleles.sequence` | 胚系基因核苷酸序列（或氨基酸序列）|

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:GermlineGene` | 所有节点默认标签 | V2 only |

> **V2 only 说明**：GermlineGene 作为独立节点仅存在于 V2 全量版。
> **V3 说明**：V3 均衡版不建 GermlineGene 节点，相关信息作为 Antibody 节点的 `heavy_v_gene` / `light_v_gene` 属性存储（文本值），不建 `USES_GERMLINE` 边。
> **V1 说明**：V1 精简版不建 GermlineGene 节点。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| — | — | — | — | 终点节点，无出边 | — | — |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `USES_GERMLINE` | `Antibody` | **SAbDab** → **IMGT** | `chain_type`（IGH/IGK/IGL）、`match_level='family'`（家族级匹配标注）、`source_db='SAbDab'` | ~数万条（SAbDab ~14,000抗体 × VH+VL，家族级对应可能一条抗体→多个等位基因候选）| V2 only（P2 优先级）|

### 接驳精度说明

SAbDab 数据库中 `vh_or_vhh` 字段记录的是基因家族（如 `IGHV3-23`），而非具体等位基因（如 `IGHV3-23*01`）。因此 `USES_GERMLINE` 边的接驳精度为**家族级**，一条 SAbDab 记录可能对应 IMGT 中同一 gene 下的多个 allele。建边时通过 `IMGT.gene = SAbDab.vh_or_vhh` 匹配，`gene_family` 用于进一步分组查询。

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `allele` | 主键 | IMGT GENE-DB（主键，全球唯一）| ⭐⭐⭐⭐⭐ 精确（IMGT 标准）|
| `gene` | 属性 | IMGT 内部（多等位基因聚合）| ⭐⭐⭐⭐⭐ 精确 |
| `gene_family` | 属性 | SAbDab `vh_or_vhh` / `vl`（接驳键，**家族级匹配**）| ⭐⭐⭐ 家族级精度，非等位基因级，同一家族内多条记录无法区分具体等位基因 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/imgt/外挂向量库笔记.md`

**文本字段优先级**：

```
1. allele            ← IMGT 等位基因名（标识符）
2. gene_family       ← 基因家族（分类标识）
3. functionality     ← 功能状态（F/ORF/P）
```

**文本模板**：

```
{allele} (IMGT GermlineGene)
Gene: {gene} | Family: {gene_family}
Chain: {chain_type} | Region: {region_type} | Functionality: {functionality}
```

**Payload 过滤字段**：`node_type='GermlineGene'`、`chain_type`（IGH/IGK/IGL）、`region_type`（V/D/J）、`functionality`（F/ORF/P）

> **注意**：GermlineGene 节点数量极少（801条），若需序列相似性搜索，推荐基于 `sequence` 字段建独立的序列向量索引（而非语义向量）。

---

## 8. 典型查询示例

```cypher
// 找使用 IGHV3-23 基因家族的抗体
MATCH (ab:Antibody)-[:USES_GERMLINE]->(gg:GermlineGene)
WHERE gg.gene_family = 'IGHV3' AND gg.gene = 'IGHV3-23'
RETURN ab.name, ab.antibody_type, gg.allele ORDER BY ab.name

// 找所有功能性（Functional）的重链 V 基因
MATCH (gg:GermlineGene)
WHERE gg.chain_type = 'IGH' AND gg.region_type = 'V' AND gg.functionality = 'F'
RETURN gg.allele, gg.gene, gg.gene_family ORDER BY gg.gene

// 找 trastuzumab 使用的胚系基因
MATCH (ab:Antibody {name: 'trastuzumab'})-[:USES_GERMLINE]->(gg:GermlineGene)
RETURN gg.allele, gg.gene_family, gg.chain_type, gg.functionality

// 统计各胚系基因家族在治疗性抗体中的使用频率
MATCH (ab:Antibody)-[:USES_GERMLINE]->(gg:GermlineGene)
WHERE gg.chain_type = 'IGH' AND gg.region_type = 'V'
RETURN gg.gene_family, count(DISTINCT ab) AS antibody_count
ORDER BY antibody_count DESC LIMIT 20
```
