# Compound 节点

> **节点标签**：`:Compound`（降解剂子集附加 `:Degrader`）
> **主键**：`standard_inchi_key`（27位结构指纹，InChI 标准化后的哈希值）
> **节点数量**：~240万（ChEMBL 全量）；`:Degrader` 子集约 3-4万
> **核心地位**：药物发现核心节点，靶点-适应症-副作用-临床试验的多路汇聚点
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | ChEMBL `compounds` 表（~240万化合物，含小分子/多肽/大分子片段）|
| **辅来源（属性补充）** | BindingDB（活性数据接驳）、UniChem（跨库 ID 映射）、DrugCentral（适应症/副作用）、DrugBank（高质量文本描述：drug_description/mechanism_of_action/indication_text）|
| **辅来源（标签补充）** | PROTAC-DB、TPDdb（`:Degrader` 标签）、CovBinderInPDB（共价修饰标注）|
| **辅来源（边关系）** | ChEMBL/BindingDB/DrugBank（TARGETS）、ChEMBL/DrugCentral/OT/DrugBank（HAS_INDICATION）、SIDER/DrugCentral（HAS_SIDE_EFFECT）、ClinicalTrials/ChEMBL（TESTED_IN）、CovBinderInPDB（COVALENTLY_TARGETS）、PROTAC-DB/TPDdb（DEGRADES）、DrugBank（METABOLIZED_BY/TRANSPORTED_BY/INTERACTS_WITH）、PDB（HAS_STRUCTURE，⚠️空表待修）|

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `standard_inchi_key` | TEXT **PK** | **ChEMBL** | `compounds.standard_inchi_key` | 主键，27位结构哈希，跨库去重键 |
| `chembl_id` | TEXT | **ChEMBL** | `compounds.chembl_id` | ChEMBL 内部 ID（如 CHEMBL25），活性数据接驳键 |
| `pref_name` | TEXT | **ChEMBL** | `compounds.pref_name` | 化合物首选名称（约 16% 填充，多为上市药或临床候选）|
| `molecule_type` | TEXT | **ChEMBL** | `compounds.molecule_type` | Small molecule / Antibody / Oligonucleotide / Protein 等 |
| `max_phase` | INT | **ChEMBL** | `compounds.max_phase` | 最高临床阶段（0-4，NULL=未进入临床）|

### 2.2 结构与理化属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `smiles` | TEXT | **ChEMBL** | `compounds.canonical_smiles` | 规范化 SMILES 字符串 |
| `mw` | FLOAT | **ChEMBL** | `compounds.mw_freebase` | 分子量（Da）|
| `alogp` | FLOAT | **ChEMBL** | `compounds.alogp` | 脂水分配系数（LogP）|
| `tpsa` | FLOAT | **ChEMBL** | `compounds.tpsa` | 极性表面积（Å²）|
| `hba` | INT | **ChEMBL** | `compounds.hba` | 氢键受体数 |
| `hbd` | INT | **ChEMBL** | `compounds.hbd` | 氢键供体数 |

### 2.3 跨库 ID 别名属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `drugbank_id` | TEXT | **DrugBank** / **UniChem** | `drugbank_compounds.drugbank_id` | DrugBank ID（DB01234），高质量文本来源 |
| `pubchem_cid` | TEXT | **UniChem** / **PubChem** | UniChem 映射表 | PubChem Compound ID |
| `chebi_id` | TEXT | **UniChem** | UniChem 映射表 | ChEBI ID（代谢物/生化试剂）|
| `drugcentral_id` | TEXT | **DrugCentral** | `drugcentral_compounds.struct_id` | DrugCentral 结构 ID |

### 2.4 文本描述属性（向量库来源）

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `drug_description` | TEXT | **DrugBank** | `drugbank_compounds.description` | 高质量药物描述（DrugBank 编写，约上市药覆盖）|
| `mechanism_of_action` | TEXT | **DrugBank** | `drugbank_compounds.mechanism_of_action` | 作用机制描述（DrugBank）|
| `indication_text` | TEXT | **DrugBank** | `drugbank_compounds.indication` | 适应症文本描述（DrugBank）|

### 2.5 降解剂专用属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `degrader_type` | TEXT | **PROTAC-DB** / **TPDdb** | — | PROTAC / MolecularGlue / LYTAC |
| `is_covalent` | BOOL | **CovBinderInPDB** | `cov_modifications` | 是否为共价药物 |
| `reactive_group` | TEXT | **CovBinderInPDB** | `cov_modifications.reactive_group` | 共价反应基团类型（Acrylamide/Chloroacetamide 等）|

---

## 3. 节点标签

Neo4j 多标签机制，同一节点可同时带多个标签：

| 标签 | 来源数据库 | 条件 | 版本 |
|------|-----------|------|------|
| `:Compound` | — | 所有节点默认标签 | V1/V2/V3 |
| `:Degrader` | **PROTAC-DB** / **TPDdb** | 在降解剂数据库中有记录（PROTAC/MolecularGlue/LYTAC）约 3-4万 | V2/V3 |

> **V1 说明**：V1 中 Antibody 和 ADC 也作为 Compound 的子标签（`:Antibody` `:ADC`），在 V2/V3 中抗体和 ADC 升级为独立节点类型。
> **降解剂说明**：PROTAC/MolecularGlue/LYTAC 等不作为独立节点类型，以 `:Compound:Degrader` 多标签表示，`DEGRADES` 边仅从 `:Degrader` 子集发出。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `TARGETS` | `Protein` | **ChEMBL** | `activities` + `target_uniprot` | `activity_type`, `pchembl_value`, `confidence_score`, `source_db='ChEMBL'` | ~1,040万（人源靶点）| V1/V2/V3 |
| `TARGETS` | `Protein` | **BindingDB** | `bindingdb_activities` | `activity_type`, `activity_value`, `activity_unit`, `source_db='BindingDB'` | ~50万（去重后）| V2/V3 |
| `TARGETS` | `Protein` | **DrugBank** | `drug_targets` | `actions`, `known_action`, `source_db='DrugBank'` | ~17,000（known_action=yes）| V2/V3 |
| `HAS_INDICATION` | `Disease` | **ChEMBL** | `drug_indication` | `max_phase_for_ind`, `source_db='ChEMBL'` | ~数十万 | V1/V2/V3 |
| `HAS_INDICATION` | `Disease` | **DrugCentral** | `indication` | `umls_cui`, `source_db='DrugCentral'` | ~数万 | V2/V3 |
| `HAS_INDICATION` | `Disease` | **DrugBank** | `drugbank_indications` | `source_db='DrugBank'` | ~数万（DrugBank 收录药物）| V2/V3 |
| `HAS_SIDE_EFFECT` | `SideEffect` | **SIDER** | `se_nlp_indication`（NLP_indication 可用部分）| `source_db='SIDER'` | ~5,110条 NLP 记录 | V2 only（V3 降为属性）|
| `HAS_SIDE_EFFECT` | `SideEffect` | **DrugCentral** | `drugcentral_side_effects` | `source_db='DrugCentral'` | ~数万 | V2 only |
| `TESTED_IN` | `ClinicalTrial` | **ChEMBL** + **ClinicalTrials** | ChEMBL-NCT 映射表 | `source_db='ChEMBL-NCT'` | ~76,000条 | V2/V3 |
| `HAS_STRUCTURE` | `PDBEntry` | **PDB** | `entry_ligands`（⚠️ 空表）| — | **0（目前空表，P2 待修复）** | V2/V3（待修）|
| `COVALENTLY_TARGETS` | `Protein` | **CovBinderInPDB** | `cov_modifications` | `residue_type`, `residue_number`, `reactive_group` | ~7,375 修饰事件 | V2 only |
| `DEGRADES` | `Protein` | **PROTAC-DB** / **TPDdb** | `protac_bioactivities` / `tpd_compounds` | `dc50_nm`, `dmax_pct`, `e3_ligase`, `source_db` | ~3.5万活性记录（仅 `:Degrader` 子集）| V2/V3 |
| `METABOLIZED_BY` | `Protein` | **DrugBank** | `drug_enzymes` | `actions`（substrate/inhibitor/inducer）| ~9,000（CYP/UGT 等）| V2/V3 |
| `TRANSPORTED_BY` | `Protein` | **DrugBank** | `drug_transporters` | `actions` | ~4,000（P-gp/BCRP 等）| V2/V3 |
| `INTERACTS_WITH` | `Compound` | **DrugBank** | `drug_drug_interactions` | `description`, `severity` | ~300,000 DDI 对 | V2（P2 优先级）|

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `CARRIES` | `ADC` | **ADCdb** | `source_db='ADCdb'`（FK 多为 NULL，降级文本匹配）| 部分（ADCdb payload FK 缺失）| V2 only |
| `INTERACTS_WITH` | `Compound` | **DrugBank** | `description`, `severity` | ~300,000 DDI 对（双向存储）| V2 |

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `standard_inchi_key` | 主键 | ChEMBL `compounds`、BindingDB（结构去重）、UniChem 映射、PROTAC-DB/TPDdb（化学结构对齐）| ⭐⭐⭐⭐⭐ 精确，跨库去重最可靠方式 |
| `chembl_id` | 属性 | ChEMBL `activities`、ChEMBL-NCT 映射（TESTED_IN 边）| ⭐⭐⭐⭐⭐ 精确 |
| `drugbank_id` | 属性 | DrugBank `drug_targets/enzymes/transporters/drug_drug_interactions`、DrugBank 文本描述 | ⭐⭐⭐⭐⭐ 精确（上市药覆盖率高）|
| `drugcentral_id` | 属性 | DrugCentral `indication`、DrugCentral 副作用 | ⭐⭐⭐⭐ 精确（仅上市药）|
| `pubchem_cid` | 属性 | PubChem（UniChem 中转）| ⭐⭐⭐⭐ 精确，依赖 UniChem 映射完整性 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/chembl/外挂向量库笔记.md`、`../银层数据整理分析/drugbank/外挂向量库笔记.md`

**文本字段优先级**：

```
1. drug_description        ← DrugBank（最高质量，仅上市/临床药物有）
2. mechanism_of_action     ← DrugBank
3. indication_text         ← DrugBank
4. pref_name               ← ChEMBL（无 DrugBank 文本时的兜底标识）
```

**文本模板**：

```
{pref_name} ({chembl_id})
InChIKey: {standard_inchi_key} | Max Phase: {max_phase} | Type: {molecule_type}
{drug_description}
Mechanism: {mechanism_of_action}
Indication: {indication_text}
```

**Payload 过滤字段**：`node_type='Compound'`、`max_phase`、`molecule_type`、`degrader_type`、`is_covalent`

---

## 8. 典型查询示例

```cypher
// 找所有已批准（Phase 4）的激酶抑制剂
MATCH (c:Compound)-[r:TARGETS]->(p:Protein)
WHERE c.max_phase = 4 AND p.protein_class = 'Kinase'
RETURN c.pref_name, c.chembl_id, p.gene_name ORDER BY p.gene_name

// 找阿司匹林（aspirin）的所有靶点和活性数据
MATCH (c:Compound {pref_name: 'ASPIRIN'})-[r:TARGETS]->(p:Protein)
RETURN p.gene_name, r.activity_type, r.pchembl_value, r.source_db

// 找 PROTAC 降解剂降解 BRD4 的活性数据
MATCH (c:Compound:Degrader)-[r:DEGRADES]->(p:Protein {gene_name: 'BRD4'})
RETURN c.pref_name, c.chembl_id, r.dc50_nm, r.dmax_pct, r.e3_ligase ORDER BY r.dc50_nm

// 找与 metformin 发生 DDI 的药物
MATCH (c1:Compound {pref_name: 'METFORMIN'})-[r:INTERACTS_WITH]->(c2:Compound)
RETURN c2.pref_name, r.description, r.severity ORDER BY r.severity
```
