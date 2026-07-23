# Protein 节点

> **节点标签**：`:Protein`
> **主键**：`uniprot_id`（UniProt Accession，如 `P04637`）
> **节点数量**：20,416（人源 Swiss-Prot reviewed）；扩充后 +~2.5万（鼠/大鼠）+少量病原体轻量节点
> **核心地位**：全图最重要的枢纽节点，几乎所有其他库都以 `uniprot_id` 为接驳锚点
> **最后更新**：2026-03-25

---

## 1. 节点概述与主来源

| 维度 | 内容 |
|------|------|
| **主来源** | UniProt SwissProt（`uniprot.db` → `proteins` 表）|
| **辅来源（属性补充）** | STRING（功能描述文本）、ChEMBL（靶点物种信息）、DrugBank（代谢/转运上下文）|
| **辅来源（标签补充）** | DRAMP（`:AMP` 标签）、UniProt LOCATION（`:Nucleus` 等 V3 亚细胞定位标签）|
| **辅来源（边关系）** | STRING / GO / Reactome / KEGG / PDB / ChEMBL / BindingDB / DrugBank / CovBinderInPDB / PROTAC-DB / TPDdb / TheraSAbDab / SAbDab / DepMap / Open Targets |

### 物种分层策略

| Tier | 物种 | 规模 | 入库策略 |
|------|------|------|----------|
| Tier 1 | 人（Homo sapiens） | ~20,416 | 全量属性 + 全量边（GO/Pathway/PPI/PDB/靶点等）|
| Tier 2 | 鼠（Mus musculus）/ 大鼠（Rattus norvegicus）| ~2.5万 | 核心属性 + `ORTHOLOG_OF` 边；GO/Pathway/PPI 不重建，通过正交关系间接访问 |
| Tier 3 | 抗感染病原体（疟原虫/结核菌/金葡菌等）| ChEMBL target 中出现的关键靶点 | 轻量节点：仅 `chembl_target_id` + `gene_name`，无 UniProt 全注释 |

---

## 2. 属性清单

### 2.1 核心标识属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `uniprot_id` | TEXT **PK** | **UniProt** | `proteins.accession` | 主键，全局稳定 ID |
| `gene_name` | TEXT | **UniProt** | `proteins.gene_name` | HGNC 基因名（99.3% 填充，135条转座子/内源性病毒正常缺失）|
| `protein_name` | TEXT | **UniProt** | `proteins.protein_name` | 推荐全称，100% 填充 |
| `organism` | TEXT | **UniProt** | `proteins.organism` | `Homo sapiens` / `Mus musculus` 等（防止人鼠误合并的强制字段）|
| `tier` | INT | 计算字段 | — | 1=人源 / 2=鼠源大鼠 / 3=病原体 |
| `is_reviewed` | BOOL | **UniProt** | — | 全部 `true`（仅入库 SwissProt reviewed）|

### 2.2 序列与理化属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `seq_length` | INT | **UniProt** | `proteins.seq_length` | 氨基酸长度（aa）|
| `mass_dalton` | INT | **UniProt** | `proteins.mass_dalton` | 理论分子量（Da）|
| `ec_number` | TEXT | **UniProt** | `proteins.ec_number` | EC 号（21.4% 有值，仅酶类；多值用 `; ` 分隔；V3 作属性，V2 建独立 ECNumber 节点）|

### 2.3 功能分类属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `protein_class` | TEXT | **UniProt** | `annotations` WHERE type=`KEYWORD` | 精选 10 个靶点分类关键词（Kinase / GPCR / Ion channel / Nuclear receptor 等），计算字段 |
| `protein_existence` | TEXT | **UniProt** | — | 证据等级（1=实验验证，2=推断）|

### 2.4 文本描述属性（向量库来源）

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `function_text` | TEXT | **UniProt** | `annotations` WHERE type=`FUNCTION` | 功能描述自由文本，94% 覆盖，向量库核心字段 |
| `subunit_text` | TEXT | **UniProt** | `annotations` WHERE type=`SUBUNIT` | 复合物组成描述（Homodimer/Heterodimer 等）|
| `tissue_specificity` | TEXT | **UniProt** | `annotations` WHERE type=`TISSUE SPECIFICITY` | 组织表达特异性 |
| `ptm_text` | TEXT | **UniProt** | `annotations` WHERE type=`PTM` | 翻译后修饰描述 |
| `string_annotation` | TEXT | **STRING** | `proteins.annotation` | STRING 数据库的蛋白功能摘要（补充 UniProt 描述）|

### 2.5 跨库 ID 别名属性

| 属性 | 类型 | 来源数据库 | 来源表/字段 | 说明 |
|------|------|-----------|-----------|------|
| `ensembl_gene_id` | TEXT | **UniProt** | `xrefs` WHERE db_name=`Ensembl` | Ensembl 基因 ID（Gene 节点接驳键）|
| `entrez_id` | TEXT | **UniProt** | `xrefs` WHERE db_name=`GeneID` | NCBI Gene ID（ClinVar/DepMap 接驳）|
| `string_id` | TEXT | **UniProt** / **STRING** | `xrefs` WHERE db_name=`STRING` | STRING 蛋白 ID（PPI 边接驳键）|
| `pdb_ids` | TEXT[] | **UniProt** | `xrefs` WHERE db_name=`PDB` | 关联 PDB 结构列表（辅助，精确接驳走 SIFTS）|
| `chembl_target_id` | TEXT | **ChEMBL** | `target_uniprot.target_chembl_id` | ChEMBL 靶点 ID（Tier 3 病原体蛋白的主 ID）|

---

## 3. 节点标签

Neo4j 多标签机制，同一节点可同时带多个标签：

| 标签 | 来源数据库 | 条件 | 版本 |
|------|-----------|------|------|
| `:Protein` | — | 所有节点默认标签 | V1/V2/V3 |
| `:AMP` | **DRAMP** | `dramp_sequences.uniprot` 有对应的蛋白 | V2/V3（替代独立 AMP 节点）|
| `:Nucleus` | **UniProt** | `annotations` WHERE type=`LOCATION` AND value=`Nucleus` | V3（SubcellularLocation 降级为标签）|
| `:Membrane` | **UniProt** | `annotations` WHERE type=`LOCATION` AND value=`Cell membrane` | V3 |
| `:Secreted` | **UniProt** | `annotations` WHERE type=`LOCATION` AND value=`Secreted` | V3 |
| *(其他约 70 种亚细胞定位词)* | **UniProt** | LOCATION 注释值 | V3 |

> **V2 说明**：V2 中 SubcellularLocation 建独立节点，不再用标签方式，改用 `LOCATED_IN` 边。
> **V3 说明**：标签方式支持 `MATCH (p:Protein:Nucleus)` 快速过滤，但无法做反向遍历（"Nucleus 下的所有蛋白"需全表扫描）。

---

## 4. 出边（该节点发出的关系）

| 边类型 | 目标节点 | 来源数据库 | 来源表 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|--------|-----------|------|------|
| `ANNOTATED_WITH` | `GOTerm` | **UniProt** / **GO** | `annotations`（type=GO:BP/MF/CC）| `evidence_code`, `qualifier` | ~270,000 条 | V2/V3 |
| `PARTICIPATES_IN` | `Pathway` | **UniProt**（Reactome xref）| `xrefs` WHERE db_name=`Reactome` | `source_db='Reactome'` | ~12,000 条 | V2/V3 |
| `PARTICIPATES_IN` | `Pathway` | **KEGG** | `pathway_genes` via gene_name | `source_db='KEGG'` | ~数万条 | V2/V3 |
| `LOCATED_IN` | `SubcellularLocation` | **UniProt** | `annotations` WHERE type=`LOCATION` | `topology`（膜拓扑）| ~34,000 条 | V2 only |
| `HAS_EC` | `ECNumber` | **UniProt** | `proteins.ec_number`（拆分）| — | ~4,370 条 | V2 only |
| `HAS_STRUCTURE` | `PDBEntry` | **UniProt** xref / **PDB** SIFTS | `xrefs` WHERE db_name=`PDB` / SIFTS 表 | `chain_id`, `uniprot_start`, `uniprot_end` | ~234,000 条 | V2/V3（轻量）|
| `ORTHOLOG_OF` | `Protein` | **UniProt** | `xrefs` WHERE db_name=`OMA` | `ortholog_source` | 人↔鼠↔大鼠 ~数万 | V2 |
| `INTERACTS_WITH` | `Protein` | **STRING** | `interactions` | `combined_score`, `experiments_score` | ~200-400万（score≥400）| V2/V3 |

---

## 5. 入边（其他节点指向该节点的关系）

| 边类型 | 来源节点 | 来源数据库 | 关键边属性 | 规模 | 版本 |
|--------|---------|-----------|-----------|------|------|
| `ENCODES` | `Gene` | **UniProt** Ensembl xref | `is_canonical` | ~2万 | V2/V3 |
| `TARGETS` | `Compound` | **ChEMBL** | `activity_type`, `pchembl_value`, `confidence_score` | ~1,040万（人源）| V1/V2/V3 |
| `TARGETS` | `Compound` | **BindingDB** | `activity_type`, `activity_value`, `activity_unit` | ~50万（去重）| V2/V3 |
| `TARGETS` | `Compound` | **DrugBank** | `actions`, `known_action` | ~17,000（known_action=yes）| V2/V3 |
| `COVALENTLY_TARGETS` | `Compound` | **CovBinderInPDB** | `residue_type`, `residue_number`, `reactive_group` | ~7,375 修饰事件 | V2 |
| `METABOLIZED_BY` | `Compound` | **DrugBank** | `actions`（substrate/inhibitor/inducer）| ~9,000 | V2/V3 |
| `TRANSPORTED_BY` | `Compound` | **DrugBank** | `actions` | ~4,000 | V2/V3 |
| `DEGRADES` | `Compound:Degrader` | **PROTAC-DB** / **TPDdb** | `dc50_nm`, `dmax_pct`, `e3_ligase` | ~3.5万活性记录 | V2/V3 |
| `TARGETS` | `Antibody` | **TheraSAbDab** | `affinity_nm`, `affinity_type` | ~数千（89% NULL，数据质量受限）| V2/V3 |
| `TARGETS` | `Antibody` | **SAbDab** | `affinity_nm` | 结构抗体抗原对 | V2/V3 |
| `ASSOCIATED_WITH` | `Gene` | **Open Targets** | `overall_score`, `genetic_score` | ~百万（score≥0.1）| V2/V3（间接，经 Gene 节点）|
| `HAS_DEPENDENCY` | `CellLine` | **DepMap** | `gene_effect` | ~数百万（effect≤-0.5）| V2 only |
| `ENCODED_BY` | `AMP` | **DRAMP** | — | ~284 条（有 UniProt 的 AMP）| V2 only（V3 合并入 Protein:AMP）|

---

## 6. 跨库接驳键汇总

| 接驳键 | 类型 | 对接的数据库 | 接驳质量 |
|--------|------|------------|---------|
| `uniprot_id`（Accession）| 主键 | ChEMBL `target_uniprot`、BindingDB `targets`、STRING `proteins`、PDB `chain_uniprot`、DrugBank `drug_targets/enzymes/transporters`、CovBinderInPDB `cov_modifications`、ADCdb `antigens`、PROTAC-DB `protac_bioactivities`、TPDdb `tpd_compounds`、DRAMP `dramp_sequences` | ⭐⭐⭐⭐⭐ 精确，最高可信度 |
| `gene_name`（HGNC symbol）| 属性 | KEGG `genes`、DepMap `gene_effect`、GWAS `mapped_gene`、ClinVar `gene_symbol` | ⭐⭐⭐⭐ 基本可靠，少量命名差异 |
| `ensembl_gene_id` | 属性 | Open Targets `targets`、ClinVar xref | ⭐⭐⭐⭐⭐ 精确 |
| `string_id` | 属性 | STRING `interactions` | ⭐⭐⭐⭐⭐ 精确 |
| `pdb_ids` | 属性 | PDB `chain_uniprot`、SIFTS | ⭐⭐⭐⭐⭐ 精确 |

---

## 7. 向量库文本化策略（汇总）

> 详细见：`../银层数据整理分析/uniprot/外挂向量库笔记.md`

**文本字段优先级**：

```
1. function_text        ← UniProt annotations.FUNCTION（94% 覆盖，最核心）
2. subunit_text         ← UniProt annotations.SUBUNIT
3. tissue_specificity   ← UniProt annotations.TISSUE SPECIFICITY
4. ptm_text             ← UniProt annotations.PTM
5. string_annotation    ← STRING proteins.annotation（补充）
```

**文本模板**：

```
{protein_name} ({gene_name})
UniProt: {uniprot_id} | Organism: {organism} | Length: {seq_length} aa
{function_text}
Subcellular location: {subcellular_locations}
Subunit: {subunit_text}
Tissue specificity: {tissue_specificity}
EC: {ec_number}
```

**Payload 过滤字段**：`node_type='Protein'`、`organism`、`tier`、`protein_class`、`gene_name`

---

## 8. 典型查询示例

```cypher
// 找所有人源激酶蛋白
MATCH (p:Protein)
WHERE p.organism = 'Homo sapiens' AND p.protein_class = 'Kinase'
RETURN p.gene_name, p.protein_name

// 找 EGFR 的所有抑制剂（活性 IC50 < 10 nM）
MATCH (c:Compound)-[r:TARGETS]->(p:Protein {gene_name: 'EGFR'})
WHERE r.activity_type = 'IC50' AND r.activity_value < 10 AND r.activity_unit = 'nM'
RETURN c.pref_name, r.activity_value ORDER BY r.activity_value

// 找 TP53 参与的通路
MATCH (p:Protein {gene_name: 'TP53'})-[:PARTICIPATES_IN]->(pw:Pathway)
RETURN pw.name, pw.source

// 找核定位且被 CYP3A4 代谢的药物
MATCH (c:Compound)-[:METABOLIZED_BY]->(p:Protein {gene_name: 'CYP3A4'})
RETURN c.pref_name, c.max_phase ORDER BY c.max_phase DESC
```
