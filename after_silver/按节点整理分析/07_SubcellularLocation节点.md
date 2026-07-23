# SubcellularLocation 节点

> **节点标签**：`:SubcellularLocation`
> **主键**：`location_name`（UniProt 控制词汇，如 `Nucleus`、`Cell membrane`）
> **节点数量**：~70种（UniProt LOCATION 注释的标准词汇表）
> **核心地位**：蛋白亚细胞定位的语义节点，支持按细胞器/膜区域过滤蛋白集合（V2）
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | UniProt `annotations` 表（type=`LOCATION`，value 字段即控制词汇）|
| **辅来源（属性补充）** | GO CC 命名空间（go_cc_id 属性，与 GO:CC 术语对应，可选）|
| **辅来源（边关系）** | UniProt（LOCATED_IN 入边：蛋白→亚细胞定位，V2 only）|

### 版本策略说明

| 版本 | 设计方式 | 优缺点 |
|------|---------|--------|
| **V2 全量版** | 独立 SubcellularLocation 节点 + `LOCATED_IN` 边 | 支持双向遍历（"Nucleus 中有哪些蛋白"），但增加约 3.4万条边 |
| **V3 均衡版** | 降级为 Protein 节点标签（`:Nucleus`、`:Membrane`、`:Secreted` 等）| 支持 `MATCH (p:Protein:Nucleus)` 快速过滤，但无法从定位节点向蛋白反向遍历 |
| **V1 精简版** | 降级为 Protein 属性数组 `subcellular_locations[]` | 最简单，不支持任何基于定位的图遍历 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `location_name` | TEXT **PK** | **UniProt** | `annotations.value` WHERE type=`LOCATION` | 主键，UniProt 标准控制词汇（如 Nucleus、Cytoplasm、Mitochondrion）|
| `go_cc_id` | TEXT | **GO** | GO CC 命名空间（可选映射）| 对应 GO Cellular Component 术语 ID（如 GO:0005634 = Nucleus），可选属性 |

### 2.2 常见亚细胞定位词汇示例

| location_name | 说明 | 典型蛋白示例 |
|--------------|------|------------|
| `Nucleus` | 细胞核 | 转录因子、DNA 修复蛋白 |
| `Cytoplasm` | 细胞质 | 信号蛋白、代谢酶 |
| `Cell membrane` | 细胞膜 | 受体、离子通道 |
| `Secreted` | 分泌蛋白 | 细胞因子、激素 |
| `Mitochondrion` | 线粒体 | 呼吸链蛋白、凋亡蛋白 |
| `Endoplasmic reticulum` | 内质网 | 膜蛋白、糖基化酶 |
| `Lysosome` | 溶酶体 | 水解酶、PROTAC E3 底物受体 |

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:SubcellularLocation` | 所有节点默认标签 | V2 only |

> **V2 only 说明**：SubcellularLocation 作为独立节点仅存在于 V2 全量版。
> **V3 标签化说明**：V3 将每个 location_name 对应为 Protein 节点的附加标签（`:Nucleus`、`:Membrane` 等约 70 种），不再建独立 SubcellularLocation 节点，也不建 `LOCATED_IN` 边。
> **注意**：V3 标签方式支持 `MATCH (p:Protein:Nucleus)` 的快速过滤索引，但无法执行 `MATCH (loc:SubcellularLocation {name:'Nucleus'})<-[:LOCATED_IN]-(p:Protein)` 的反向遍历。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| — | — | — | — | 终点节点，无出边 | — | — |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `LOCATED_IN` | `Protein` | **UniProt** | `topology`（膜拓扑：Extracellular/Cytoplasmic/Transmembrane）| ~34,000条（人源蛋白定位注释）| **V2 only** |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `location_name` | 主键 | UniProt `annotations.value`（type=LOCATION）| ⭐⭐⭐⭐⭐ 精确，UniProt 控制词汇表 |
| `go_cc_id` | 可选属性 | GO CC 命名空间（`GOTerm` 节点中对应词条）| ⭐⭐⭐ 映射不完整，GO CC 颗粒度更细 |

---

## 7. 向量库文本化策略（汇总）

> SubcellularLocation 节点数量极少（~70种），不单独建向量索引。
> 亚细胞定位信息作为 Protein 节点文本的一部分，附属于蛋白向量化策略。
> 参考：`../银层数据整理分析/uniprot/外挂向量库笔记.md`（Protein 节点向量化文本包含 `subcellular_locations` 字段）

**Payload 过滤字段**（作为 Protein 向量 payload 使用时）：`subcellular_location`、`topology`

---

## 8. 典型查询示例

```cypher
// V2 版：找所有定位在细胞核的人源蛋白
MATCH (p:Protein)-[:LOCATED_IN]->(loc:SubcellularLocation {location_name: 'Nucleus'})
WHERE p.organism = 'Homo sapiens'
RETURN p.gene_name, p.protein_name LIMIT 50

// V3 版：等效查询（使用标签）
MATCH (p:Protein:Nucleus)
WHERE p.organism = 'Homo sapiens'
RETURN p.gene_name, p.protein_name LIMIT 50

// 找分泌蛋白中有药物靶点的（V2）
MATCH (p:Protein)-[:LOCATED_IN]->(loc:SubcellularLocation {location_name: 'Secreted'})
MATCH (c:Compound)-[:TARGETS]->(p)
WHERE c.max_phase = 4
RETURN p.gene_name, c.pref_name LIMIT 30

// 统计各亚细胞定位的蛋白数量（V2）
MATCH (p:Protein)-[:LOCATED_IN]->(loc:SubcellularLocation)
WHERE p.organism = 'Homo sapiens'
RETURN loc.location_name, count(p) AS protein_count ORDER BY protein_count DESC
```
