# GOTerm 节点

> **节点标签**：`:GOTerm`
> **主键**：`go_id`（GO:xxxxxxx 格式，如 `GO:0008150`）
> **节点数量**：48,251（BP 30,840 / MF 12,825 / CC 4,586）
> **核心地位**：蛋白功能语义注释的标准载体，支持 GO 层级推理和富集分析
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | GO（Gene Ontology）`go-basic.obo` 文件，通过 `go.db` 银层入库 |
| **辅来源（属性补充）** | 无，GO 本体自包含 |
| **辅来源（边关系）** | UniProt（ANNOTATED_WITH 入边：蛋白→GO 注释）、GO 本体层级（IS_A 出边：GO:BP/MF/CC 层级关系）|

### GO 三大命名空间

| 命名空间 | 缩写 | 数量 | 描述 |
|---------|------|------|------|
| Biological Process | BP | 30,840 | 生物学过程（如细胞凋亡、信号转导）|
| Molecular Function | MF | 12,825 | 分子功能（如激酶活性、DNA 结合）|
| Cellular Component | CC | 4,586 | 细胞组成成分（如线粒体、细胞膜）|

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `go_id` | TEXT **PK** | **GO** | `terms.go_id` | 主键，格式 GO:xxxxxxx（7位数字）|
| `name` | TEXT | **GO** | `terms.name` | GO 术语名称（如 "protein kinase activity"），100% 填充 |
| `namespace` | TEXT | **GO** | `terms.namespace` | biological_process / molecular_function / cellular_component |
| `definition` | TEXT | **GO** | `terms.definition` | 官方定义文本，向量库核心字段 |
| `is_obsolete` | BOOL | **GO** | `terms.is_obsolete` | 是否已废弃（过时术语），入库时可过滤 `is_obsolete=false` |

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:GOTerm` | 所有节点默认标签 | V2/V3 |

> **V1 说明**：V1 精简版中 GOTerm 不建独立节点，GO 术语作为 Protein 节点的 `go_terms[]` 数组属性存储，无法做 GO 层级遍历。
> **V2/V3 说明**：V2 和 V3 均建独立 GOTerm 节点，支持 `IS_A` 层级边的祖先/后代遍历，以及基于 GO 术语的反向查询（"哪些蛋白具有此功能"）。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `IS_A` | `GOTerm` | **GO** | `term_hierarchy`（is_a/part_of/regulates 关系）| `relation_type`（is_a/part_of/regulates/positively_regulates/negatively_regulates）| ~数十万条（GO 全层级）| V2/V3 |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `ANNOTATED_WITH` | `Protein` | **UniProt** / **GO** | `evidence_code`（IEA/EXP/IDA/IPI 等）、`qualifier`（involved_in/enables/located_in）| ~270万条（人源蛋白 × GO 注释）| V2/V3 |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `go_id` | 主键 | UniProt `annotations`（type=GO:BP/MF/CC）的 GO ID、GO 本体层级、SubcellularLocation 节点（go_cc_id 属性，V2 中 CC 命名空间对应）| ⭐⭐⭐⭐⭐ 精确，GO ID 全球唯一稳定 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/go/外挂向量库笔记.md`

**文本字段优先级**：

```
1. definition    ← GO terms.definition（官方定义，向量库核心）
2. name          ← GO terms.name（术语名称）
```

**文本模板**：

```
{name} ({go_id})
Namespace: {namespace}
Definition: {definition}
```

**Payload 过滤字段**：`node_type='GOTerm'`、`namespace`（biological_process/molecular_function/cellular_component）、`is_obsolete`

---

## 8. 典型查询示例

```cypher
// 找所有注释了"kinase activity"的人源蛋白
MATCH (p:Protein)-[r:ANNOTATED_WITH]->(g:GOTerm)
WHERE g.name = 'protein serine/threonine kinase activity'
AND p.organism = 'Homo sapiens'
RETURN p.gene_name, p.uniprot_id, r.evidence_code

// 找 GO 术语 "DNA repair" 的所有子类（向下遍历 2 层）
MATCH (child:GOTerm)-[:IS_A*1..2]->(parent:GOTerm)
WHERE parent.name = 'DNA repair'
RETURN child.go_id, child.name, child.namespace

// 找 TP53 的所有分子功能 GO 注释（含层级祖先）
MATCH (p:Protein {gene_name: 'TP53'})-[:ANNOTATED_WITH]->(g:GOTerm)
WHERE g.namespace = 'molecular_function'
RETURN g.go_id, g.name ORDER BY g.name

// 统计每个 GO CC 术语下注释的蛋白数量
MATCH (p:Protein)-[:ANNOTATED_WITH]->(g:GOTerm)
WHERE g.namespace = 'cellular_component' AND p.organism = 'Homo sapiens'
RETURN g.name, count(p) AS protein_count ORDER BY protein_count DESC LIMIT 20
```
