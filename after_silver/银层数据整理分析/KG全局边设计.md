# KG 全局边（关系）设计

> **配套文件**：[KG全局节点类型设计.md](KG全局节点类型设计.md)（节点主键/属性已在此文件定义，本文件只定义边）
> **设计原则**：
> - 边属性只记录「这条边本身的度量/来源」，不重复存储两端节点已有的属性
> - `source_db` 属性标注数据来自哪个库，支持置信度分层
> - 边用大写下划线命名（`TARGETS`），方向为 `(主体)→(客体)`
> **最后更新**：2026-03-25（新增 DrugBank：TARGETS/HAS_INDICATION 增加来源；新增 METABOLIZED_BY / TRANSPORTED_BY / INTERACTS_WITH 三条边）

---

## 一、边类型总览

| # | 边类型 | 主体 | 客体 | 主来源 | 预估规模 | 优先级 |
|---|--------|------|------|--------|---------|--------|
| **蛋白质核心** | | | | | | |
| 1 | `INTERACTS_WITH` | Protein | Protein | STRING | ~2,000万（人） | P0 核心 |
| 2 | `ANNOTATED_WITH` | Protein | GOTerm | UniProt/GO | ~270万（人） | P0 核心 |
| 3 | `PARTICIPATES_IN` | Protein | Pathway | KEGG/Reactome/UniProt | ~百万级 | P0 核心 |
| 4 | `LOCATED_IN` | Protein | SubcellularLocation | UniProt | ~3.4万 | P1 |
| 5 | `HAS_EC` | Protein | ECNumber | UniProt | ~4,370 | P1 |
| 6 | `HAS_STRUCTURE` | Protein | PDBEntry | UniProt/PDB(SIFTS) | ~234,434 | P1 |
| 7 | `ORTHOLOG_OF` | Protein | Protein | UniProt xrefs | 人↔鼠↔大鼠 ~数万 | P1 |
| **基因层** | | | | | | |
| 8 | `ENCODES` | Gene | Protein | UniProt | ~2万（1:1 为主）| P1 |
| 9 | `HAS_VARIANT` | Gene | Variant | ClinVar/GWAS | ~百万级 | P2 |
| **化合物-靶点** | | | | | | |
| 10 | `TARGETS` | Compound | Protein | ChEMBL/BindingDB/**DrugBank** | ~1,000万 | P0 核心 |
| 11 | `HAS_INDICATION` | Compound | Disease | ChEMBL/DrugCentral/OT/**DrugBank** | ~数十万 | P0 核心 |
| 12 | `HAS_SIDE_EFFECT` | Compound | SideEffect | SIDER/DrugCentral | ~14万 | P1 |
| 13 | `TESTED_IN` | Compound | ClinicalTrial | ClinicalTrials/ChEMBL | ~数十万 | P1 |
| 14 | `HAS_STRUCTURE` | Compound | PDBEntry | PDB entry_ligands（待补充）| 0（目前空表）| P2 待修 |
| 15 | `COVALENTLY_TARGETS` | Compound | Protein | CovBinderInPDB | ~7,375 修饰事件 | P1 |
| **32** | **`METABOLIZED_BY`** | **Compound** | **Protein** | **DrugBank** | **~9,000（CYP/UGT 等）** | **P1** |
| **33** | **`TRANSPORTED_BY`** | **Compound** | **Protein** | **DrugBank** | **~4,000（P-gp/BCRP 等）** | **P1** |
| **34** | **`INTERACTS_WITH`** | **Compound** | **Compound** | **DrugBank** | **~300,000（DDI）** | **P2** |
| **疾病/变异/通路** | | | | | | |
| 16 | `IS_A` | Disease | Disease | Ontology (EFO/MONDO/MeSH) | ~数十万（层级边）| P0 核心 |
| 17 | `IS_A` | GOTerm | GOTerm | GO hierarchy | ~数十万 | P0 核心 |
| 18 | `IS_A` | Pathway | Pathway | Reactome hierarchy | ~数万 | P1 |
| 19 | `ASSOCIATED_WITH` | Variant | Disease | GWAS Catalog | ~5万（显著关联）| P1 |
| 20 | `CAUSES` | Variant | Disease | ClinVar | ~50万（pathogenic）| P1 |
| 21 | `ASSOCIATED_WITH` | Gene | Disease | Open Targets | ~百万（分数加权）| P1 |
| **功能基因组** | | | | | | |
| 22 | `HAS_DEPENDENCY` | CellLine | Gene | DepMap CRISPR | ~数百万（预过滤）| P2 |
| **抗体模态** | | | | | | |
| 23 | `TARGETS` | Antibody | Protein | Thera-SAbDab/SAbDab | ~数千（抗原） | P1 |
| 24 | `HAS_INDICATION` | Antibody | Disease | Thera-SAbDab | ~数千 | P1 |
| 25 | `USES_GERMLINE` | Antibody | GermlineGene | SAbDab→IMGT | ~数万（VH/VL 家族级）| P2 |
| 26 | `HAS_STRUCTURE` | Antibody | PDBEntry | SAbDab | ~8,723 | P1 |
| **新型降解剂模态** | | | | | | |
| 27 | `DEGRADES` | Compound:Degrader | Protein | PROTAC-DB/TPDdb | ~3.5万活性记录 | P1 |
| **ADC 模态** | | | | | | |
| 28 | `COMPOSED_OF` | ADC | Antibody | ADCdb | 部分（FK 多为 NULL，降级文本匹配）| P2 |
| 29 | `CARRIES` | ADC | Compound | ADCdb | 部分 | P2 |
| **抗菌肽** | | | | | | |
| 30 | `ENCODED_BY` | AMP | Protein | DRAMP→UniProt | ~284（有 UniProt 的 AMP）| P2 |
| **临床层** | | | | | | |
| 31 | `STUDIES` | ClinicalTrial | Disease | ClinicalTrials | ~数十万 | P1 |

---

## 二、边类型详细定义

---

### 1. `(Protein)-[:INTERACTS_WITH]->(Protein)`

**方向**：无向（实际存双向或只存一条 + is_directed 属性）
**来源**：STRING（`protein_interactions` 表）
**筛选**：`combined_score >= 400`（中等置信度以上，STRING 建议阈值）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `combined_score` | INT | `combined_score` | STRING 综合置信度（0-1000）|
| `experiments_score` | INT | `experiments_score` | 实验证据分项得分 |
| `database_score` | INT | `database_score` | 数据库收录分项得分 |
| `textmining_score` | INT | `textmining_score` | 文本挖掘分项得分 |
| `coexpression_score` | INT | `coexpression_score` | 共表达分项得分 |
| `source_db` | TEXT | — | 固定值 `"STRING"` |

**实际规模**：STRING 银层全量 **13,715,404** 条（含所有分值）；`score≥400` 子集估计 ~200-400万条

---

### 2. `(Protein)-[:ANNOTATED_WITH]->(GOTerm)`

**方向**：Protein → GOTerm
**来源**：UniProt `annotations` 表（type 含 `GO:BP`/`GO:MF`/`GO:CC`）
**筛选**：去掉 evidence_code = `IEA`（电子注释，低质量）可选；默认保留全量

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `evidence_code` | TEXT | annotation 中解析 | IDA/IMP/IEA/ISS 等 GO 证据码 |
| `qualifier` | TEXT | annotation 中解析 | `enables`/`involved_in`/`located_in` 等 |
| `source_db` | TEXT | — | 固定值 `"UniProt-GO"` |

**预估规模**：人类 ~270,000 条 GO 注释边（UniProt Swiss-Prot 人源）

---

### 3. `(Protein)-[:PARTICIPATES_IN]->(Pathway)`

**方向**：Protein → Pathway
**来源 A（Reactome）**：UniProt `xrefs` 表（`db_name='Reactome'`），`xref_id` = Reactome pathway ID
**来源 B（KEGG）**：通过 UniProt gene_name → KEGG gene entry → KEGG pathway（需 KEGG `kegg_gene_pathways` 表）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `source_db` | TEXT | — | `"Reactome"` 或 `"KEGG"` |
| `pathway_role` | TEXT | （可选）| 如 `"substrate"`/`"enzyme"` — KEGG 有部分角色信息 |

**预估规模**：UniProt→Reactome ~55.6% 人源蛋白有 xref，约 ~12,000 条；KEGG 蛋白-通路对 ~数万

---

### 4. `(Protein)-[:LOCATED_IN]->(SubcellularLocation)`

**来源**：UniProt `annotations` 表（type=`LOCATION`，共 34,253 行）
**注意**：多个 UniProt 定位描述映射到同一标准词汇（如「Membrane」)

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `evidence` | TEXT | annotation value 中解析 | `{ECO:0000269|PubMed:…}` 证据标注 |
| `topology` | TEXT | annotation value 中解析 | `Single-pass type I membrane protein` 等 |
| `source_db` | TEXT | — | 固定值 `"UniProt"` |

**预估规模**：~34,000 条

---

### 5. `(Protein)-[:HAS_EC]->(ECNumber)`

**来源**：UniProt `proteins.ec_number`（约 4,370 条，4 级编号如 `1.1.1.1`）
**注意**：一个蛋白可有多个 EC 号（多功能酶），存为多条边

| 属性 | 类型 | 说明 |
|------|------|------|
| `source_db` | TEXT | 固定值 `"UniProt"` |

---

### 6. `(Protein)-[:HAS_STRUCTURE]->(PDBEntry)`

**来源**：SIFTS 映射（PDB 银层 `sifts_mappings` 表）；也可来自 UniProt `xrefs(db_name='PDB')`
**优先用 SIFTS**（残基级比对，质量更高）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `chain_id` | TEXT | `sifts_mappings.chain_id` | PDB 链 ID |
| `uniprot_start` | INT | `sifts_mappings.uniprot_start` | UniProt 序列起始位 |
| `uniprot_end` | INT | `sifts_mappings.uniprot_end` | UniProt 序列终止位 |
| `source_db` | TEXT | — | `"SIFTS"` 或 `"UniProt-xref"` |

**预估规模**：234,434 条 SIFTS 映射（跨 72,525 UniProt × 234,434 PDB ID）

---

### 7. `(Protein)-[:ORTHOLOG_OF]->(Protein)`

**方向**：双向（存单向 + 反向可通过图遍历推导）
**来源**：UniProt `xrefs(db_name='OMA'/'OrthoMCL')`；或通过基因名 + 物种过滤推导

| 属性 | 类型 | 说明 |
|------|------|------|
| `ortholog_source` | TEXT | `"OMA"` / `"gene_name_match"` |
| `source_species` | TEXT | 如 `"MOUSE"` → `"HUMAN"` |

**用途**：鼠源/大鼠蛋白通过此边间接访问人源蛋白的 GO/Pathway/STRING 注释，避免重复建边

---

### 8. `(Gene)-[:ENCODES]->(Protein)`

**来源**：UniProt `proteins.gene_name` + Ensembl xref
**注意**：多数 1:1；isoform 时 1 Gene → 多 Protein（需 UniProt isoform 数据）

| 属性 | 类型 | 说明 |
|------|------|------|
| `is_canonical` | BOOL | 是否为规范 isoform |
| `source_db` | TEXT | `"UniProt"` |

---

### 9. `(Gene)-[:HAS_VARIANT]->(Variant)`

> ⚠️ **可选**：Variant 节点本身可存 `gene_symbol` 属性。若查询频繁需要从 Gene 找 Variant，才建此边。

**来源**：ClinVar `clinvar_variants.gene_id` → Gene；GWAS `gwas_associations.mapped_gene`

| 属性 | 类型 | 说明 |
|------|------|------|
| `source_db` | TEXT | `"ClinVar"` / `"GWAS"` |

---

### 10. `(Compound)-[:TARGETS]->(Protein)`

**这是整个 KG 最核心的边类型之一。**
**来源 A（ChEMBL）**：`activities` 表（~1,000万行，已过滤 standard_relation/pchembl_value）
**来源 B（BindingDB）**：`bindingdb_activities` 表（绑定活性，~100万行）
**来源 C（DrugBank）**：`drug_targets` 表（~20,000 行，known_action=yes 为高质量子集）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `activity_type` | TEXT | `standard_type` | IC50/Ki/Kd/EC50 等（ChEMBL/BindingDB）；`action`（DrugBank）|
| `activity_value` | REAL | `standard_value` | 数值（已标准化单位）；DrugBank 通常无精确数值 |
| `activity_unit` | TEXT | `standard_units` | `nM` 为主 |
| `pchembl_value` | REAL | `pchembl_value` | -log10(活性 M)，≥5 为活性阈值（ChEMBL/BindingDB 独有）|
| `assay_type` | TEXT | `assay_type` | B=结合 / F=功能 / A=ADMET |
| `assay_id` | TEXT | `assay_id` / `assay_chembl_id` | ChEMBL assay ID（溯源）|
| `relation` | TEXT | `standard_relation` | `=`/`>`/`<`（精确/上限/下限）|
| `actions` | TEXT | DrugBank `drug_targets.actions` | inhibitor/agonist/antagonist/… （DrugBank 来源）|
| `known_action` | TEXT | DrugBank `drug_targets.known_action` | yes/no/unknown（DrugBank 来源，`yes` 为直接靶点）|
| `cell_line` | TEXT | 关联 assay | 实验细胞系（部分有）|
| `source_db` | TEXT | — | `"ChEMBL"` / `"BindingDB"` / `"DrugBank"` |
| `confidence_score` | INT | ChEMBL `confidence_score` | 0-9，9=单靶点直接测活（ChEMBL 独有）|

**预估规模**：ChEMBL 人源 ~1,040万；BindingDB ~50万；DrugBank ~17,000（known_action=yes，人源）
**筛选建议**：
- ChEMBL/BindingDB：`pchembl_value >= 5.0` + `assay_type IN ('B','F')` + `confidence_score >= 4`
- DrugBank：`known_action = 'yes'` + `organism = 'Humans'`（无活性数值，作为药理靶点补充）

---

### 11. `(Compound)-[:HAS_INDICATION]->(Disease)`

**来源 A（ChEMBL）**：`drug_indications` 表（efo_id → Disease 节点）
**来源 B（DrugCentral）**：`drugcentral_indications`（含 FDA 批准状态）
**来源 C（Open Targets）**：`ot_associations`（Evidence 分数加权）
**来源 D（DrugBank）**：`drug_categories`（MeSH → Disease；结构化，覆盖所有 approved/investigational）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `max_phase` | INT | ChEMBL `max_phase_for_ind` | 0-4，4=已批准（ChEMBL 独有）|
| `approved` | BOOL | DrugCentral `approved` | FDA 批准状态（DrugCentral 独有）|
| `association_score` | REAL | Open Targets `overall_score` | 0-1，证据综合分（OT 独有）|
| `mesh_id` | TEXT | DrugBank `drug_categories.mesh_id` | MeSH 分类 ID（DrugBank 来源；接驳 ontology.db MeSH 节点）|
| `source_db` | TEXT | — | `"ChEMBL"` / `"DrugCentral"` / `"OpenTargets"` / `"DrugBank"` |
| `efo_id` | TEXT | ChEMBL efo_id | 接驳 Disease 主键（EFO 精确）|

**预估规模**：ChEMBL ~38,000；DrugCentral ~7,500；OT ~数十万；DrugBank ~50,000（drug_categories 按 MeSH）
**DrugBank 接驳说明**：`drug_categories.mesh_id` 格式（如 `D000970`）需匹配 ontology.db `terms.term_id`（MeSH 格式 `MESH:D000970`），加前缀即可。

---

### 12. `(Compound)-[:HAS_SIDE_EFFECT]->(SideEffect)`

**来源 A（SIDER）**：`sider_nlp_indications` 表（注意：仅 NLP_indication 5,110 行可用，atc_codes 全为 NULL）
**来源 B（DrugCentral）**：`drugcentral_ae` 表

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `frequency` | TEXT | SIDER `freq_description` | 常见/不常见/罕见等（文本，不统一）|
| `detection_method` | TEXT | SIDER `type` | `NLP`（文献挖掘）|
| `source_db` | TEXT | — | `"SIDER"` / `"DrugCentral"` |

**预估规模**：SIDER ~5,110 条可用记录；DrugCentral 不良反应 ~数千条

---

### 13. `(Compound)-[:TESTED_IN]->(ClinicalTrial)`

**来源 A（ChEMBL）**：`nct_to_chembl` 表（~76,000 条 NCT-ChEMBL 对）
**来源 B（ClinicalTrials）**：`ct_interventions` 表（含药物名，需文本匹配）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `role` | TEXT | ct_interventions `intervention_type` | DRUG/BIOLOGICAL/DEVICE |
| `source_db` | TEXT | — | `"ChEMBL-NCT"` / `"ClinicalTrials"` |

**优先使用 ChEMBL-NCT 对**（质量高，已做人工比对）；ClinicalTrials 药物名文本匹配准确率较低

---

### 14. `(Compound)-[:HAS_STRUCTURE]->(PDBEntry)` ⚠️ 待修复

**来源**：PDB 银层 `entry_ligands` 表
**当前状态**：**entry_ligands 为空表（0行）** — 银层建设遗漏
**修复方案**：从 PDB 原始数据补充 HET/配体-结构对；或暂用 CovBinderInPDB 的 `cov_modifications.pdb_id` + `ccd_code` 替代
**当前优先级**：P2（不阻塞其他边建设）

---

### 15. `(Compound)-[:COVALENTLY_TARGETS]->(Protein)`

**来源**：CovBinderInPDB（`cov_binders` + `cov_modifications`）
**接驳路径**：`cov_binders.ccd_code` → 计算 InChIKey（from smiles）→ 接驳 `Compound` 节点；
`cov_modifications.target_uniprot` → `Protein` 节点
**注意**：`cov_binders.inchikey` **全为 NULL**，必须先用 RDKit 从 SMILES 计算 InChIKey 再建边

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `residue_type` | TEXT | `cov_modifications.residue_type` | 被修饰残基类型（Cys/Ser/Thr/Lys…）|
| `residue_number` | TEXT | `cov_modifications.residue_number` | 残基序号（如 `285`）|
| `binding_site` | TEXT | 计算字段 | `residue_type + residue_number`（如 `Cys285`）|
| `reactive_group` | TEXT | `cov_binders.reactive_group` | 弹头化学类型（Acrylamide/Aldehyde/…）|
| `pdb_id` | TEXT | `cov_modifications.pdb_id` | 来源结构（溯源）|
| `modification_type` | TEXT | `cov_modifications.modification_type` | 共价 vs 非共价确认 |
| `source_db` | TEXT | — | 固定值 `"CovBinderInPDB"` |

**预估规模**：7,375 条共价修饰事件（1,170 个蛋白 × 2,042 个配体的子集）
**与 `TARGETS` 的区别**：`COVALENTLY_TARGETS` 强调修饰位点精度，是结构级证据

---

### 16-18. `IS_A` 层级边（三类本体层级）

| 边类型 | 主体 | 客体 | 来源 | 规模 |
|--------|------|------|------|------|
| `(Disease)-[:IS_A]->(Disease)` | Disease | Disease | Ontology (EFO/MONDO/MeSH `term_relations`) | ~数十万 |
| `(GOTerm)-[:IS_A]->(GOTerm)` | GOTerm | GOTerm | GO `term_relations`（is_a/part_of）| ~数十万 |
| `(Pathway)-[:IS_A]->(Pathway)` | Pathway | Pathway | Reactome hierarchy（`parent_id`）| ~数万 |

**属性**：均只需 `relation_type`（`is_a` / `part_of` / `regulates`）+ `source_db`

---

### 19. `(Variant)-[:ASSOCIATED_WITH]->(Disease)`

**来源**：GWAS Catalog（`gwas_associations` 表）
**筛选**：`p_value < 5e-8`（全基因组显著性阈值）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `p_value` | REAL | `p_value` | GWAS p 值（建议存 -log10 形式）|
| `beta` | REAL | `beta` | 效应量（方向性）|
| `odds_ratio` | REAL | `odds_ratio` | OR 值（二元性状）|
| `trait` | TEXT | `mapped_trait` / `efo_trait` | 关联表型描述 |
| `study_id` | TEXT | `study_accession` | GWAS Catalog Study ID |
| `source_db` | TEXT | — | 固定值 `"GWAS"` |

---

### 20. `(Variant)-[:CAUSES]->(Disease)`

**来源**：ClinVar（`clinvar_variants` 表，`clinical_significance` 已标注）
**筛选**：`clinical_significance IN ('Pathogenic', 'Likely pathogenic')`

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `clinical_significance` | TEXT | `clinical_significance` | Pathogenic / Likely pathogenic |
| `review_status` | TEXT | `review_status` | 审核等级（1-4星）|
| `condition_name` | TEXT | `condition_name` | 疾病名（原始文本，辅助接驳 Disease）|
| `source_db` | TEXT | — | 固定值 `"ClinVar"` |

---

### 21. `(Gene)-[:ASSOCIATED_WITH]->(Disease)`

**来源**：Open Targets（`ot_associations` 表，综合多来源证据评分）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `overall_score` | REAL | `overall_score` | 0-1，综合证据评分 |
| `genetic_score` | REAL | `genetic_assoc_score` | 遗传证据分项得分 |
| `literature_score` | REAL | `literature_score` | 文献分项得分 |
| `source_db` | TEXT | — | 固定值 `"OpenTargets"` |

**预估规模**：OT ~百万级关联记录（含低分）；建议筛选 `overall_score >= 0.05`

---

### 22. `(CellLine)-[:HAS_DEPENDENCY]->(Gene)`

**来源**：DepMap（`depmap_gene_effects` 表，预过滤 `gene_effect <= -0.5`）
**语义**：该基因对该细胞系的生存"必要性"（CRISPR KO 后细胞死亡/生长抑制）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `gene_effect` | REAL | `gene_effect` | 负值越大 = 越必要（-0.5 为常用阈值）|
| `source_db` | TEXT | — | 固定值 `"DepMap"` |

**注意**：
- 原始表 ~17.5M 行，已按 `gene_effect <= -0.5` 预过滤
- 建议在 KG 中进一步筛选 `gene_effect <= -1.0` 以控制边规模

---

### 23. `(Compound:Degrader)-[:DEGRADES]->(Protein)`

> **设计决定**：PROTAC/Degrader 归类为 `Compound` 的子标签（`：Compound:Degrader`），而非独立节点类型
> **理由**：PROTAC 本质是三功能小分子，有 SMILES/InChIKey，属于 Compound 体系；独立节点会造成 `TARGETS` vs `DEGRADES` 语义重叠问题

**来源 A（PROTAC-DB）**：`protac_bioactivities` 表
**来源 B（TPDdb）**：`tpd_bioactivities` 表

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `dc50_nm` | REAL | `dc50_nm` / 聚合自 `activity_value(DC50)` | 50% 降解浓度 nM（87-92% NULL）|
| `dmax_pct` | REAL | `dmax_pct` / 聚合自 `activity_value(Dmax)` | 最大降解率 %（稀疏）|
| `ic50_nm` | REAL | `ic50_cellular_nm` / `activity_value(IC50)` | 细胞水平 IC50（部分有）|
| `e3_ligase` | TEXT | `e3_ligase` / `ligase` | E3 连接酶名（CRBN/VHL/…）|
| `degrader_type` | TEXT | `degrader_type` | PROTAC / MolecularGlue / LYTAC 等 |
| `cell_line` | TEXT | `cell_line` | 实验细胞系 |
| `source_db` | TEXT | — | `"PROTAC-DB"` / `"TPDdb"` |

**预估规模**：PROTAC-DB ~9,380 条 + TPDdb ~26,636 条（合并去重后 ~2-3 万有效记录）

**与 `TARGETS` 的区别**：
- `TARGETS`：抑制/结合（IC50/Ki/Kd）→ 蛋白功能保持，只是被阻断
- `DEGRADES`：降解消除（DC50/Dmax）→ 蛋白物理降解（UPS 通路）

---

### 24. `(Antibody)-[:TARGETS]->(Protein)`

**语义**：抗体识别的抗原蛋白
**来源 A（Thera-SAbDab）**：`targets.uniprot_id`（11% 填充，89% NULL — 严重缺失）
**来源 B（SAbDab）**：`chain_pairs.antigen_name` → 文本匹配 → Protein（需 NLP 辅助）
**注意**：Thera-SAbDab `targets.uniprot_id` 89% NULL 是银层数据质量问题，抗原信息散落在 `target_name` 文本字段

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `affinity_nm` | REAL | SAbDab `affinities.affinity_nm` × 1e9 | 亲和力 nM（⚠️ 原字段单位是 M，需 ×10⁹）|
| `affinity_type` | TEXT | SAbDab `affinities.affinity_type` | KD/IC50 等 |
| `source_db` | TEXT | — | `"TheraSAbDab"` / `"SAbDab"` |

**⚠️ 单位陷阱**：SAbDab `affinities.affinity_nm` 字段名写的是 nm 但实际单位是 **M（摩尔）**，入库时必须 `affinity_nm = affinity_nm_raw × 1e9`

---

### 25. `(Antibody)-[:HAS_INDICATION]->(Disease)`

**来源**：Thera-SAbDab `conditions_approved`/`conditions_active` 字段（文本，需 NLP 提取 → Disease 节点）
**注意**：`conditions_approved` 含 `"na"` 字符串（需过滤）；Disease 接驳准确率依赖 NLP 质量

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `approval_status` | TEXT | — | `"approved"` / `"active"` |
| `source_db` | TEXT | — | 固定值 `"TheraSAbDab"` |

---

### 26. `(Antibody)-[:USES_GERMLINE]->(GermlineGene)`

**来源**：SAbDab `chain_pairs.heavy_subclass`/`light_subclass`（家族级，如 `IGHV3`）→ IMGT `gene_family`
**精度**：家族级（如 IGHV3，包含 200 个等位基因），非等位基因级
**原因**：Thera-SAbDab `germline_v` 字段 100% NULL，暂无精确到等位基因的接驳

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `chain_type` | TEXT | — | `"heavy"` / `"light"` |
| `subclass` | TEXT | SAbDab `heavy_subclass` | 如 `IGHV3`（接驳 IMGT gene_family）|
| `source_db` | TEXT | — | `"SAbDab→IMGT"` |

---

### 27. `(Antibody)-[:HAS_STRUCTURE]->(PDBEntry)`

**来源**：SAbDab `chain_pairs.pdb_id`（8,723 个 PDB 条目有抗体抗原共晶数据）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `heavy_chain` | TEXT | `chain_pairs.Hchain` | 重链 ID |
| `light_chain` | TEXT | `chain_pairs.Lchain` | 轻链 ID |
| `antigen_chain` | TEXT | `chain_pairs.antigen_chain` | 抗原链 ID |
| `resolution_a` | REAL | SAbDab 解析的分辨率 | Å |
| `source_db` | TEXT | — | 固定值 `"SAbDab"` |

---

### 28-29. ADC 组成边（降级方案）

> **背景**：ADCdb 中 antibody_id/payload_id/linker_id 等 FK **全部为 NULL**，无法直接关联 Antibody 和 Compound 节点。
> **降级方案**：ADC 节点保存文本属性，`COMPOSED_OF`/`CARRIES` 边通过名称文本匹配尽力接驳。

#### `(ADC)-[:COMPOSED_OF]->(Antibody)`
| 属性 | 类型 | 说明 |
|------|------|------|
| `match_method` | TEXT | `"fk_join"` / `"name_match"`（标记接驳质量）|
| `source_db` | TEXT | `"ADCdb"` |

#### `(ADC)-[:CARRIES]->(Compound)` （payload）
| 属性 | 类型 | 说明 |
|------|------|------|
| `linker_type` | TEXT | Cleavable / Non-cleavable |
| `dar` | REAL | Drug-to-Antibody Ratio（如果有）|
| `match_method` | TEXT | `"name_match"` |
| `source_db` | TEXT | `"ADCdb"` |

**预估规模**：有效接驳估计 <30%（FK 全 NULL 降级为文本匹配，质量有限）

---

### 30. `(AMP)-[:ENCODED_BY]->(Protein)`

**语义**：抗菌肽来源于/由某蛋白（前体）编码
**来源**：DRAMP `dramp_sequences.uniprot` 字段（48% 填充，306 NULL）
**仅对有 UniProt ID 的 AMP 建此边**（约 284 条）

| 属性 | 类型 | 说明 |
|------|------|------|
| `source_db` | TEXT | 固定值 `"DRAMP"` |

---

### 31. `(ClinicalTrial)-[:STUDIES]->(Disease)`

**来源**：ClinicalTrials `ct_conditions` 表（疾病名文本）→ `ct_mesh_terms` 表（MeSH 接驳，质量更高）

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `condition_name` | TEXT | `ct_conditions.condition_name` | 原始文本 |
| `mesh_term` | TEXT | `ct_mesh_terms.mesh_term` | MeSH 标准化术语（推荐用此接驳 Disease）|
| `source_db` | TEXT | — | 固定值 `"ClinicalTrials"` |

### 32. `(Compound)-[:METABOLIZED_BY]->(Protein)` 🆕 DrugBank

**语义**：该化合物由某蛋白（主要是 CYP450 酶）代谢
**来源**：DrugBank `drug_enzymes` 表（~9,000 行）
**接驳**：`drug_enzymes.uniprot_id` → Protein 节点；`drugbank_id` 通过 `external_identifiers(ChEMBL)` → Compound 节点

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `actions` | TEXT | `drug_enzymes.actions` | substrate/inhibitor/inducer/…（分号分隔）|
| `known_action` | TEXT | `drug_enzymes.known_action` | yes/no/unknown |
| `source_db` | TEXT | — | 固定值 `"DrugBank"` |

**预估规模**：~9,000 条（涉及 CYP3A4/CYP2D6/CYP2C9/UGT 等主要代谢酶）
**用途**：药物代谢相互作用（DDI 机制解释）、ADMET 预测特征、代谢通路查询

---

### 33. `(Compound)-[:TRANSPORTED_BY]->(Protein)` 🆕 DrugBank

**语义**：该化合物的细胞摄取/外排由某转运体介导
**来源**：DrugBank `drug_transporters` 表（~4,000 行）
**接驳**：`drug_transporters.uniprot_id` → Protein 节点

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `actions` | TEXT | `drug_transporters.actions` | substrate/inhibitor/inducer/… |
| `known_action` | TEXT | `drug_transporters.known_action` | yes/no/unknown |
| `source_db` | TEXT | — | 固定值 `"DrugBank"` |

**预估规模**：~4,000 条（主要转运体：P-gp/ABCB1、BCRP/ABCG2、OAT1/3、OCT1/2 等）
**用途**：药物分布/排泄预测、多药耐药机制、血脑屏障穿透性判断

---

### 34. `(Compound)-[:INTERACTS_WITH]->(Compound)` 🆕 DrugBank

**语义**：两种药物之间存在药物-药物相互作用（DDI）
**来源**：DrugBank `drug_interactions` 表（~300,000 行）
**方向**：原始数据为有向（source → target），建图时补充反向边
**接驳**：两端均通过 `drugbank_id` → `external_identifiers(ChEMBL)` → InChIKey → Compound 节点

| 属性 | 类型 | 来源字段 | 说明 |
|------|------|----------|------|
| `description` | TEXT | `drug_interactions.description` | DDI 描述文本（如 "The risk of QT prolongation is increased..."）|
| `source_db` | TEXT | — | 固定值 `"DrugBank"` |

**预估规模**：~300,000 条（~130,000 对药物 × 双向）
**注意**：
- DDI 描述为文本，无结构化严重程度字段（Major/Moderate/Minor 需 NLP 提取）
- 建议 P2 入库，入库时可先仅保留 `source_db` + `description`，严重程度标注留金层处理
- 此边是 Compound-Compound 边，有别于蛋白互作 `INTERACTS_WITH`（Protein-Protein）

---

## 三、节点属性补充决策（来自研究笔记的最终确认）

> 各节点属性在 `KG全局节点类型设计.md` 中定义，此处仅记录研究笔记阶段发现的关键补充。

| 节点 | 补充属性 | 来源 | 说明 |
|------|---------|------|------|
| `Compound` | `drugbank_id` (TEXT) | **DrugBank** `drugs.drugbank_id`（直接，优先于 UniChem）| DrugBank 主键别名 |
| `Compound` | `drug_description` (TEXT) | **DrugBank** `drugs.description` | 药物描述文本（节点文本化核心）|
| `Compound` | `mechanism_of_action` (TEXT) | **DrugBank** `drugs.mechanism` | 作用机制文本（节点文本化）|
| `Compound` | `indication_text` (TEXT) | **DrugBank** `drugs.indication` | 适应症文本（节点文本化；非结构化）|
| `Compound` | `is_covalent` (BOOL) | CovBinderInPDB cov_binders.ccd_code 匹配 | 是否为共价配体 |
| `Compound` | `reactive_group` (TEXT) | CovBinderInPDB | 共价弹头类型（仅 is_covalent=true 时有值）|
| `Compound` | `degrader_type` (TEXT) | PROTAC-DB/TPDdb | PROTAC/MolecularGlue/LYTAC/…（仅降解剂有值）|
| `Compound` | `avg_mw` (REAL) | PROTAC-DB protacs 计算 | 分子量（PROTAC avg 942.7 Da）|
| `ADC` | `description` (TEXT) | **DrugBank** `drugs.description` | 已批准 ADC 的描述文本（节点文本化）|
| `ADC` | `mechanism` (TEXT) | **DrugBank** `drugs.mechanism` | 已批准 ADC 的作用机制文本 |
| `Protein` | `tier` (INT) | 物种策略 | 1=人源全注释 / 2=鼠源核心注释 |
| `Antibody` | `antibody_type` (TEXT) | Thera-SAbDab | monoclonal/bispecific/nanobody/ADC |
| `PDBEntry` | `has_covalent_ligand` (BOOL) | CovBinderInPDB cov_structures | 该结构含共价配体 |
| `AMP` | `linear_cyclic` (TEXT) | DRAMP | Linear/Cyclic/Not included yet |
| `AMP` | `activity_types` (TEXT[]) | DRAMP activity 拆分 | [Antibacterial, Antifungal, …] |
| `AMP` | `half_life` (TEXT) | DRAMP dramp_stability | 半衰期（稳定性）|

---

## 四、待解决设计问题（最终汇总）

| 问题 | 选项 | **结论** | 理由 |
|------|------|---------|------|
| PROTAC/降解剂归类 | 独立节点 vs `Compound` 子标签 | **`Compound:Degrader` 子标签** | 有 SMILES/InChIKey，本质是化合物；独立节点会造成 TARGETS/DEGRADES 语义割裂 |
| CovBinderInPDB 归类 | 独立 `CovalentBinder` 节点 vs Compound 属性 | **Compound 属性**（`is_covalent=true`）| 通过 SMILES→InChIKey 可合并入 Compound 体系 |
| AMP 归类 | `Protein` 子标签 vs 独立 `AMP` 节点 | **独立 `AMP` 节点** | AMP 序列多为合成/非 UniProt 来源；与普通蛋白查询路径不同 |
| Gene 是否独立节点 | 独立 vs Protein 属性 | **独立节点**（已确认）| ClinVar/GWAS/DepMap 以基因为单位 |
| EFO vs MONDO | 分别建节点 vs EFO 主节点 | **EFO 主节点**（已确认）| ChEMBL/GWAS 均用 EFO；MONDO id 作别名属性 |
| SAbDab affinity_nm 单位 | 直接存 vs 转换 | **入库时 ×1e9 转换为 nM** | 原字段名写 nm 但单位实为 M（Molar），必须修正 |
| DepMap gene_effect 阈值 | ≤-0.5 vs ≤-1.0 | **建议 ≤-1.0 入 KG** | -0.5 阈值仍有 ~17.5M 行；-1.0 为强依赖，控制边规模 |
| ClinicalTrials 药物接驳 | 文本名称匹配 vs MeSH路径 | **优先 ChEMBL-NCT 对**（~76,000 已对齐）；文本匹配降级 | ChEMBL-NCT 质量远高于文本匹配 |

---

## 五、边优先级建设路线

```
P0 核心（最先建，形成最小可用 KG）：
  INTERACTS_WITH（STRING PPI）
  ANNOTATED_WITH（GO 注释）
  PARTICIPATES_IN（通路）
  IS_A × 3（Disease/GO/Pathway 层级）
  TARGETS（Compound→Protein 活性）
  HAS_INDICATION（Compound→Disease 适应症）

P1 重要（第二批，填充知识深度）：
  LOCATED_IN / HAS_EC / HAS_STRUCTURE (Protein→PDB)
  ORTHOLOG_OF（跨物种桥梁）
  ENCODES（Gene→Protein）
  DEGRADES（降解剂→蛋白）
  COVALENTLY_TARGETS（共价→蛋白）
  HAS_SIDE_EFFECT / TESTED_IN / STUDIES
  ASSOCIATED_WITH × 2（Variant/Gene→Disease）
  CAUSES（ClinVar 致病变异）
  Antibody 相关：TARGETS/HAS_INDICATION/HAS_STRUCTURE

P2 补充（第三批，专项深度）：
  HAS_VARIANT（Gene→Variant）
  HAS_DEPENDENCY（DepMap 依赖性）
  USES_GERMLINE（Antibody→IMGT）
  ADC 组成边（降级方案）
  ENCODED_BY（AMP→Protein）
  HAS_STRUCTURE (Compound→PDB，待 entry_ligands 修复后)
```

---

## 六、数据库 → 边类型对照表

| 数据库 | 产出边类型 |
|--------|-----------|
| UniProt | `LOCATED_IN`, `HAS_EC`, `ORTHOLOG_OF`, `ENCODES` |
| GO | `ANNOTATED_WITH`，`IS_A`(GOTerm) |
| STRING | `INTERACTS_WITH` |
| KEGG | `PARTICIPATES_IN`（KEGG pathway），`IS_A`(Pathway 部分）|
| Reactome | `PARTICIPATES_IN`（Reactome pathway），`IS_A`(Pathway) |
| ChEMBL | `TARGETS`（主力来源），`HAS_INDICATION`，`TESTED_IN` |
| BindingDB | `TARGETS`（补充）|
| UniChem | 无独立边（补充 Compound 节点 ID 别名属性）|
| PubChem | 无独立边（补充 pubchem_cid 属性）|
| Ontology | `IS_A`(Disease) |
| ClinVar | `CAUSES`，`HAS_VARIANT` |
| GWAS | `ASSOCIATED_WITH`(Variant→Disease)，`HAS_VARIANT` |
| Open Targets | `ASSOCIATED_WITH`(Gene→Disease) |
| DrugCentral | `HAS_INDICATION`（补充），`HAS_SIDE_EFFECT`（补充）|
| SIDER | `HAS_SIDE_EFFECT` |
| PDB | `HAS_STRUCTURE`(Protein→PDB，via SIFTS) |
| DepMap | `HAS_DEPENDENCY` |
| ClinicalTrials | `TESTED_IN`（补充），`STUDIES` |
| Thera-SAbDab | `HAS_INDICATION`(Antibody→Disease) |
| SAbDab | `TARGETS`(Antibody→Protein)，`USES_GERMLINE`，`HAS_STRUCTURE`(Antibody→PDB) |
| IMGT | 无独立边（`GermlineGene` 节点来源，被 `USES_GERMLINE` 引用）|
| ADCdb | `COMPOSED_OF`，`CARRIES`（降级方案）|
| PROTAC-DB | `DEGRADES` |
| TPDdb | `DEGRADES`（补充），`HAS_INDICATION`(Compound:Degrader→Disease) |
| CovBinderInPDB | `COVALENTLY_TARGETS` |
| DRAMP | `ENCODED_BY` |
