# ECNumber 节点

> **节点标签**：`:ECNumber`
> **主键**：`ec_number`（如 `1.1.1.1`，IUBMB 酶委员会编号）
> **节点数量**：~4,370（人源酶的 EC 号，来自 UniProt `proteins.ec_number`）
> **核心地位**：酶功能分类的标准编号节点，支持按催化反应类型过滤蛋白（V2 only）
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | UniProt `proteins` 表的 `ec_number` 字段（约 21.4% 的人源蛋白有 EC 号）|
| **辅来源（属性补充）** | IUBMB 酶命名委员会（enzyme_name 字段可从 BRENDA/ExplorEnz 补充）|
| **辅来源（边关系）** | UniProt（HAS_EC 入边：蛋白→EC 号，V2 only）|

### EC 号结构说明

| EC 编号段 | 含义 | enzyme_class 值 |
|----------|------|----------------|
| EC 1.x.x.x | 氧化还原酶（Oxidoreductases）| 1 |
| EC 2.x.x.x | 转移酶（Transferases）| 2 |
| EC 3.x.x.x | 水解酶（Hydrolases）| 3 |
| EC 4.x.x.x | 裂解酶（Lyases）| 4 |
| EC 5.x.x.x | 异构酶（Isomerases）| 5 |
| EC 6.x.x.x | 连接酶（Ligases）| 6 |
| EC 7.x.x.x | 转位酶（Translocases）| 7（新增第7类）|

### 版本策略说明

| 版本 | 设计方式 | 说明 |
|------|---------|------|
| **V2 全量版** | 独立 ECNumber 节点 + `HAS_EC` 边 | 支持 "找所有激酶（EC 2.7.x.x）" 等按大类过滤的查询 |
| **V3 均衡版** | EC 号降级为 Protein 节点的 `ec_number` 属性 | `ec_number` 多值用 `; ` 分隔（同 UniProt 原始格式）|
| **V1 精简版** | EC 号降级为 Protein 属性 | 同 V3 处理方式 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `ec_number` | TEXT **PK** | **UniProt** | `proteins.ec_number`（拆分多值后的单个 EC 号）| 主键，格式 x.x.x.x（4 段点分隔）|
| `enzyme_class` | INT | 计算字段 | EC 号第一段数字 | 1-7，对应 7 大酶类 |
| `enzyme_name` | TEXT | **IUBMB** / 计算字段 | — | 酶的推荐名称（如 "alcohol dehydrogenase"），可从 BRENDA 补充 |

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:ECNumber` | 所有节点默认标签 | **V2 only** |

> **V2 only 说明**：ECNumber 节点仅存在于 V2 全量版。
> **V3 说明**：V3 中 `ec_number` 直接作为 Protein 节点属性存储（多值用 `; ` 分隔），不建独立节点，也不建 `HAS_EC` 边。
> **多值处理**：同一蛋白可有多个 EC 号（如同工酶或多功能酶），V2 中建多条 `HAS_EC` 边指向不同 ECNumber 节点。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| — | — | — | — | 终点节点，无出边 | — | — |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `HAS_EC` | `Protein` | **UniProt** | — | ~4,370条（人源酶类蛋白，含多值拆分后多条）| **V2 only** |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `ec_number` | 主键 | UniProt `proteins.ec_number`、BRENDA（酶反应数据库）、KEGG（酶反应接驳 Pathway）| ⭐⭐⭐⭐⭐ 精确，IUBMB 全球标准编号 |

---

## 7. 向量库文本化策略（汇总）

> ECNumber 节点数量极少（~4,370种），不单独建向量索引。
> EC 号信息作为 Protein 节点文本的一部分，附属于蛋白向量化策略。
> 参考：`../银层数据整理分析/uniprot/外挂向量库笔记.md`（Protein 节点向量化文本包含 `ec_number` 字段）

**Payload 过滤字段**（作为 Protein 向量 payload 使用时）：`ec_number`、`enzyme_class`

---

## 8. 典型查询示例

```cypher
// V2 版：找所有蛋白激酶（EC 2.7.x.x）
MATCH (p:Protein)-[:HAS_EC]->(ec:ECNumber)
WHERE ec.ec_number STARTS WITH '2.7.'
AND p.organism = 'Homo sapiens'
RETURN p.gene_name, ec.ec_number ORDER BY ec.ec_number

// V3 版：等效查询（使用 Protein 属性）
MATCH (p:Protein)
WHERE p.ec_number CONTAINS '2.7.' AND p.organism = 'Homo sapiens'
RETURN p.gene_name, p.ec_number

// 找所有水解酶（EC 3.x.x.x）的已批准药物靶点
MATCH (c:Compound)-[:TARGETS]->(p:Protein)-[:HAS_EC]->(ec:ECNumber)
WHERE ec.enzyme_class = 3 AND c.max_phase = 4
RETURN p.gene_name, ec.ec_number, c.pref_name ORDER BY p.gene_name

// 统计各酶类（7大类）的蛋白分布
MATCH (p:Protein)-[:HAS_EC]->(ec:ECNumber)
WHERE p.organism = 'Homo sapiens'
RETURN ec.enzyme_class, count(DISTINCT p) AS protein_count ORDER BY ec.enzyme_class
```
