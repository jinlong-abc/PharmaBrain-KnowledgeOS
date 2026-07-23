# ADC 节点

> **节点标签**：`:ADC`
> **主键**：`adc_id`（DRG0XXXXX，ADCdb 内部 ID）
> **节点数量**：Tier1+Tier2 入库约 115-135条（DrugBank 已批准 15-20条 + ADCdb Phase1+ ~115条）；Tier3 ~2,039条暂不入库
> **核心地位**：抗体偶联药物复合模态节点，整合抗体+payload+靶点的三元结构
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | ADCdb（`adcdb.db` 银层，全量 ADC 数据）|
| **辅来源（属性补充）** | DrugBank（已批准/晚期 ADC 的高质量描述：description/mechanism_of_action，通过 drugbank_id 接驳）|
| **辅来源（边关系）** | Antibody（COMPOSED_OF 出边：ADC→抗体）、Compound（CARRIES 出边：ADC→payload）、Protein（TARGETS 出边：ADC→靶点，DrugBank drug_targets 精确接驳）|

### 数据分层策略（Tier 分级）

| Tier | 来源 | 数量 | 数据质量 | 入库策略 |
|------|------|------|---------|---------|
| **Tier 1** | DrugBank 已批准 ADC | 15-20条 | ⭐⭐⭐⭐⭐ 最高（DrugBank 编审，description/mechanism 完整）| 全量入库，完整属性 |
| **Tier 2** | ADCdb Phase 1+（含 Phase 2/3）| ~115条 | ⭐⭐⭐ 中等（ADCdb 结构化数据，FK 缺失）| 入库，核心属性 |
| **Tier 3** | ADCdb Investigative（临床前/发现阶段）| ~2,039条 | ⭐ 低（数据不完整）| **暂不入库** |

### ADCdb 已知数据质量问题

| 问题 | 描述 | 影响 |
|------|------|------|
| FK 全 NULL | `adcdb_adcs` 表中 antibody_id/payload_compound_id 等外键全部为 NULL | `COMPOSED_OF` 和 `CARRIES` 边需降级为文本匹配，精度受限 |
| linkers/payload_targets 表为空 | linker 化学信息和 payload 靶点表为空表 | 无法从 ADCdb 直接获取 linker 结构和细胞毒素靶点 |
| bioactivities 存 NCT 号 | ADCdb `bioactivities` 表中存的是临床试验 NCT 号而非活性数据 | 该表不可用于药效活性查询 |
| 解决方案 | Tier1 通过 DrugBank `drug_targets` 精确接驳靶点蛋白 | 仅 DrugBank 收录的 ADC 能有精确 TARGETS 边 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `adc_id` | TEXT **PK** | **ADCdb** | `adcdb_adcs.adc_id` | 主键，ADCdb 内部 ID（DRG0XXXXX）|
| `name` | TEXT | **ADCdb** | `adcdb_adcs.name` | ADC 名称（如 T-DM1、enfortumab vedotin）|
| `drug_status` | TEXT | **ADCdb** | `adcdb_adcs.status` | 开发阶段（Approved/Phase 3/Phase 2/Phase 1/Investigative）|
| `drugbank_id` | TEXT | **DrugBank** | 通过名称匹配接驳 | DrugBank ID（Tier1 精确接驳键）|

### 2.2 ADC 结构属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `dar` | FLOAT | **ADCdb** | `adcdb_adcs.drug_antibody_ratio` | 药物抗体比（DAR，典型值 2-8）|
| `linker_type` | TEXT | **ADCdb** | `adcdb_adcs.linker_type` | Linker 类型（Cleavable/Non-cleavable）|
| `antibody_name` | TEXT | **ADCdb** | `adcdb_adcs.antibody_name`（文本降级）| 抗体组分名称（ADCdb FK NULL 时的文本替代）|
| `payload_name` | TEXT | **ADCdb** | `adcdb_adcs.payload_name`（文本降级）| payload 细胞毒素名称（ADCdb FK NULL 时的文本替代）|
| `target_name` | TEXT | **ADCdb** | `adcdb_adcs.target`（文本降级）| 靶点名称（ADCdb FK NULL 时的文本替代）|
| `approval_info` | TEXT | **ADCdb** / **DrugBank** | `adcdb_adcs.approval_year` | 获批年份/信息 |

### 2.3 文本描述属性（Tier1 DrugBank 补充）

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `description` | TEXT | **DrugBank** | `drugbank_compounds.description` | ADC 药物描述（仅 DrugBank 收录的已批准 ADC 有此字段）|
| `mechanism` | TEXT | **DrugBank** | `drugbank_compounds.mechanism_of_action` | 作用机制描述（DrugBank）|

---

## 3. 节点标签

| 标签 | 条件 | 版本 |
|------|------|------|
| `:ADC` | 所有节点默认标签 | V2 only |

> **V2 only 说明**：ADC 作为独立节点仅存在于 V2 全量版。
> **V1 说明**：V1 精简版中 ADC 以 `Compound:ADC` 多标签形式存在，不建独立节点类型。
> **注意**：鉴于 ADCdb FK 全 NULL 的质量问题，V3 均衡版也暂不建独立 ADC 节点，将已批准 ADC 纳入 Compound 节点体系（加 `:ADC` 标签）。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `COMPOSED_OF` | `Antibody` | **ADCdb** | `adcdb_adcs.antibody_name`（文本降级匹配 Antibody 节点）| `source_db='ADCdb'`，`match_type='name_fuzzy'`（降级标注）| 部分（FK NULL，降级文本匹配，覆盖率有限）| V2 only |
| `CARRIES` | `Compound` | **ADCdb** | `adcdb_adcs.payload_name`（文本降级匹配 Compound 节点）| `source_db='ADCdb'`，`match_type='name_fuzzy'`（降级标注）| 部分（FK NULL，降级）| V2 only |
| `TARGETS` | `Protein` | **DrugBank** | `drug_targets`（Tier1 DrugBank 精确接驳）| `actions`, `known_action`, `source_db='DrugBank'` | ~15-20条（仅 DrugBank 已批准 ADC）| V2 only |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| — | — | — | 无入边，ADC 为图中的起点节点 | — | — |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `adc_id` | 主键 | ADCdb 内部表连接 | ⭐⭐⭐⭐⭐ 精确（ADCdb 内部）|
| `drugbank_id` | 属性 | DrugBank（Tier1 精确接驳，description/mechanism/drug_targets）| ⭐⭐⭐⭐⭐ 精确（仅已批准 ADC，覆盖率约 15-20条）|
| `name` | 属性 | ADCdb antibody_name/payload_name 文本匹配（降级方案）| ⭐⭐⭐ 文本模糊匹配，精度受限，需人工验证 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/adcdb/外挂向量库笔记.md`、`../银层数据整理分析/drugbank/外挂向量库笔记.md`

**文本字段优先级**：

```
1. description     ← DrugBank（Tier1 已批准 ADC，最高质量）
2. mechanism       ← DrugBank mechanism_of_action
3. name            ← ADCdb（Tier2/3 兜底，仅名称标识）
4. antibody_name + payload_name + target_name  ← ADCdb 文本字段（补充信息）
```

**文本模板**：

```
{name} ({adc_id}) | Status: {drug_status}
DAR: {dar} | Linker: {linker_type}
Antibody: {antibody_name} | Payload: {payload_name} | Target: {target_name}
{description}
Mechanism: {mechanism}
```

**Payload 过滤字段**：`node_type='ADC'`、`drug_status`、`linker_type`、`dar`

---

## 8. 典型查询示例

```cypher
// 找所有已批准的 ADC 及其靶点
MATCH (adc:ADC {drug_status: 'Approved'})-[:TARGETS]->(p:Protein)
RETURN adc.name, p.gene_name, adc.dar, adc.linker_type ORDER BY adc.name

// 找靶向 HER2（ERBB2）的 ADC
MATCH (adc:ADC)-[:TARGETS]->(p:Protein {gene_name: 'ERBB2'})
RETURN adc.name, adc.drug_status, adc.dar ORDER BY adc.drug_status

// 找 T-DM1 的抗体组分和 payload
MATCH (adc:ADC {name: 'T-DM1'})
OPTIONAL MATCH (adc)-[:COMPOSED_OF]->(ab:Antibody)
OPTIONAL MATCH (adc)-[:CARRIES]->(c:Compound)
RETURN adc.name, adc.antibody_name, ab.name AS matched_antibody,
       adc.payload_name, c.pref_name AS matched_payload

// 找使用 Cleavable linker 的 ADC
MATCH (adc:ADC)
WHERE adc.linker_type = 'Cleavable'
RETURN adc.name, adc.drug_status, adc.target_name ORDER BY adc.drug_status
```
