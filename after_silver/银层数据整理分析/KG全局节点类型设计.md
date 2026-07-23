# KG 全局节点类型设计

> **配套文件**：[KG全局边设计.md](KG全局边设计.md)（边类型/属性定义在此文件）
> **原则**：节点主键确定跨库去重策略；节点属性只存"这个实体本身的静态属性"，关系相关数据放边上
>
> **最后更新**：2026-03-25（新增 DrugBank 银层，更新 Compound/ADC 节点设计）

---

## 一、节点类型总览

| # | 节点类型 | 英文标签 | 主键 | 主来源 | 实际数量 | 设计状态 |
|---|---------|---------|------|--------|---------|---------|
| 1 | 蛋白质 | `Protein` | `uniprot_id` | UniProt | 20,416（人）+ 扩充鼠/大鼠 ~2.5万 | ✅ |
| 2 | 基因 | `Gene` | `ensembl_gene_id` | UniProt xrefs / HGNC | ~2万（人，有UniProt对应的）| ✅ |
| 3 | 小分子化合物 | `Compound` | `standard_inchi_key` | ChEMBL | ~240万（ChEMBL全量）+ 降解剂子标签 | ✅ |
| 4 | 疾病/表型 | `Disease` | `term_id` | Ontology (EFO+MONDO+MeSH) | EFO 16,101 + MONDO 13,634 + MeSH ~31,110 | ✅ |
| 5 | GO术语 | `GOTerm` | `go_id` | GO | 48,251（BP 30,840 / MF 12,825 / CC 4,586）| ✅ |
| 6 | 通路 | `Pathway` | `pathway_id` | KEGG + Reactome | KEGG 370 + Reactome 2,848 | ✅ |
| 7 | 亚细胞定位 | `SubcellularLocation` | `location_name` | UniProt LOCATION 词表 | ~70 种标准词汇 | ✅ |
| 8 | EC号 | `ECNumber` | `ec_number` | UniProt | ~4,370（人源酶）| ✅ |
| 9 | 变异/突变 | `Variant` | `variant_id` | ClinVar + GWAS | ClinVar 全量 ~百万；入KG筛选 pathogenic ~20-30万 | ✅ |
| 10 | 副作用 | `SideEffect` | `meddra_id` | SIDER | ~5,110 条 NLP 记录（MedDRA PT 级别）| ✅ |
| 11 | PDB结构条目 | `PDBEntry` | `pdb_id` | PDB (SIFTS) | 234,434 个与人类蛋白关联的结构 | ✅ |
| 12 | 临床试验 | `ClinicalTrial` | `nct_id` | ClinicalTrials | 439,658（全为 INTERVENTIONAL）| ✅ |
| 13 | 细胞系 | `CellLine` | `depmap_id` | DepMap | 1,907 总；排除 133 Non-Cancerous → 1,774 | ✅ |
| 14 | 抗体 | `Antibody` | `antibody_id` | Thera-SAbDab / SAbDab | Thera-SAbDab ~2,200 治疗性 + SAbDab 结构库 | ✅ |
| 15 | ADC | `ADC` | `adc_id` | ADCdb | ~300（⚠️ FK 全NULL，降级方案）| ✅（降级）|
| 16 | 抗菌肽 | `AMP` | `dramp_id` | DRAMP 3.0 | **590**（非~3万，银层实际数量）| ✅ |
| 17 | 胚系基因 | `GermlineGene` | `allele` | IMGT | **801**（IGH/IGK/IGL，V/D/J 全等位基因）| ✅ |

> **关于 PROTAC/降解剂**：经研究笔记调研确认，PROTAC/MolecularGlue/LYTAC 等降解剂**不作为独立节点类型**，以 `Compound` 节点 + `:Degrader` 附加标签（multi-label）表示。理由详见第二节第3条。

---

## 二、各节点类型详细说明

---

### 1. Protein（蛋白质）

**主键**：`uniprot_id`（UniProt Accession，如 `P00533`；多物种区分靠 `organism` 属性，不拼接到主键）
**主来源**：UniProt（proteins 表）
**实际数量**：20,416 人源精选蛋白（Swiss-Prot reviewed）

**物种分层策略（已确认）**：

| Tier | 物种 | 规模 | 注释策略 |
|------|------|------|----------|
| Tier 1 | 人（HUMAN） | ~2万 | 全量注释图：GO/Pathway/STRING PPI/PDB/SubcellularLocation/ECNumber 所有边 |
| Tier 2 | 鼠（MOUSE）/ 大鼠（RAT） | ~2.5万 | 核心属性 + `ORTHOLOG_OF` → 人源 + 活性数据边；GO/Pathway/STRING 不重建，通过 ORTHOLOG_OF 间接访问 |
| Tier 3 | 抗感染病原体（疟原虫/结核/金葡菌/锥虫等）| ChEMBL target 中出现的关键靶点 | 轻量节点，仅 chembl_target_id + gene_name，无 UniProt 全注释 |

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `uniprot_id` | TEXT PK | UniProt `proteins.uniprot_id` | 主键 |
| `gene_name` | TEXT | UniProt `proteins.gene_name` | HGNC 基因名 |
| `protein_name` | TEXT | UniProt `proteins.protein_name` | 全称 |
| `organism` | TEXT | UniProt `proteins.organism` | HUMAN / MOUSE / RAT 等 |
| `sequence_length` | INT | UniProt `proteins.sequence_length` | 序列长度（aa）|
| `protein_existence` | TEXT | UniProt | 证据等级（1=实验验证）|
| `is_reviewed` | BOOL | — | Swiss-Prot（reviewed=1）vs TrEMBL |
| `tier` | INT | 计算字段 | 1=人源 / 2=鼠源大鼠 / 3=病原体 |

---

### 2. Gene（基因）

**主键**：`ensembl_gene_id`（如 `ENSG00000146648`）
**主来源**：UniProt xrefs（Ensembl 交叉引用）+ HGNC gene_name
**辅来源**：ClinVar `gene_id`，GWAS `mapped_gene`，DepMap gene symbols
**实际数量**：~2万（人类蛋白编码基因，与 UniProt 有对应的）

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `ensembl_gene_id` | TEXT PK | UniProt xrefs / ClinVar | 主键 |
| `hgnc_symbol` | TEXT | UniProt gene_name / HGNC | 基因符号（如 EGFR）|
| `entrez_id` | TEXT | ClinVar `gene_id` / UniProt xrefs | NCBI Gene ID（ClinVar 接驳用）|

**独立 Gene 节点的必要性**（已确认）：
- ClinVar 变异以 `gene_id`（Entrez）为单位，而非蛋白 UniProt
- GWAS 关联到 `mapped_gene`（基因符号）
- DepMap 依赖性评分以基因为单位（同一基因的所有 isoform 合并计算）
- 若仅用 `Protein.gene_name` 属性，无法从 Gene 方向遍历以上三库的关系

---

### 3. Compound（小分子化合物）

**主键**：`standard_inchi_key`（27位结构指纹，InChI 标准化后的哈希值，跨库去重键）
**主来源**：ChEMBL `compounds` 表（~240万化合物）
**辅来源**：BindingDB / UniChem / DrugCentral / **DrugBank**（补充 ID 别名 + 高质量文本描述）

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `standard_inchi_key` | TEXT PK | ChEMBL / 计算 | 主键 |
| `chembl_id` | TEXT | ChEMBL | ID 别名（如 CHEMBL25）|
| `pref_name` | TEXT | ChEMBL | 优先名称 |
| `max_phase` | INT | ChEMBL | 0-4（4=上市药物）|
| `molecule_type` | TEXT | ChEMBL | Small molecule / Antibody / PROTAC 等 |
| `smiles` | TEXT | ChEMBL | SMILES 结构 |
| `mw` | REAL | ChEMBL / DrugBank | 分子量 |
| `alogp` / `tpsa` / `hba` / `hbd` | REAL | ChEMBL / DrugBank | Lipinski 属性 |
| `drugbank_id` | TEXT | **DrugBank**（直接）/ UniChem | ID 别名（如 DB00001；DrugBank 直接来源优先于 UniChem）|
| `pubchem_cid` | TEXT | UniChem / PubChem / DrugBank | ID 别名 |
| `chebi_id` | TEXT | UniChem | ID 别名 |
| `drugcentral_id` | INT | UniChem / DrugCentral | ID 别名 |
| **`drug_description`** | TEXT | **DrugBank** `drugs.description` | 药物完整描述文本（~200-500字，节点文本化核心来源）|
| **`mechanism_of_action`** | TEXT | **DrugBank** `drugs.mechanism` | 作用机制文本（节点文本化）|
| **`indication_text`** | TEXT | **DrugBank** `drugs.indication` | 适应症文本（非结构化，节点文本化；精确适应症走 `HAS_INDICATION` 边）|
| **`is_covalent`** | BOOL | **CovBinderInPDB**（计算）| 是否为共价配体（通过 SMILES→InChIKey 接驳 cov_binders）|
| **`reactive_group`** | TEXT | **CovBinderInPDB** | 弹头化学类型（仅 is_covalent=true 时有值）|
| **`degrader_type`** | TEXT | **PROTAC-DB / TPDdb** | PROTAC / MolecularGlue / LYTAC / ATTEC 等（仅降解剂有值）|

**DrugBank 文本字段策略说明**：
- `drug_description` / `mechanism_of_action` / `indication_text` 仅对有 DrugBank 条目的 ~5,000-6,000 个药物有值（其余 ChEMBL 化合物为 NULL）
- 这三个字段是**节点文本化（向量库）** 的核心来源，其他库无同等质量的自由文本
- `indication_text` 与 `HAS_INDICATION` 边不冲突：前者用于语义检索，后者用于精确图查询

**`:Degrader` 子标签策略（已确认）**：

PROTAC/MolecularGlue/LYTAC 等降解剂在化学结构上是小分子，有 SMILES/InChIKey，应归入 Compound 体系。通过 Neo4j 多标签（multi-label）机制表达：节点同时带 `:Compound` 和 `:Degrader` 两个标签。

- **理由**：避免 `TARGETS`（抑制型）和 `DEGRADES`（降解型）关系语义割裂；同一分子被两个孤立节点代表会引入接驳复杂性
- **实现**：PROTAC-DB `protacs.inchikey`（100% 填充）可直接入 Compound 节点；TPDdb 无 inchikey 字段，需用 RDKit 从 SMILES 计算
- **规模**：PROTAC-DB 6,107 + TPDdb 27,905（去重后估计 ~3-4 万个 `:Degrader` 子节点）

---

### 4. Disease（疾病/表型）

**主键**：`term_id`（本体原生格式，如 `EFO:0000305` / `MONDO:0004989` / `MESH:D001943`）
**主来源**：Ontology（EFO + MONDO + MeSH 合并，ontology.db `terms` 表）

**实际数量**：EFO 16,101 + MONDO 13,634 + MeSH ~31,110 ≈ **~6 万**（含重叠，通过 `IS_SAME_AS` xref 联通）

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `term_id` | TEXT PK | Ontology | 主键（EFO/MONDO/MeSH 原生格式）|
| `name` | TEXT | Ontology | 疾病名称 |
| `ontology_source` | TEXT | — | EFO / MONDO / MeSH |
| `definition` | TEXT | Ontology | 定义（部分有）|
| `omim_id` | TEXT | Ontology xrefs | OMIM 疾病 ID |
| `icd10_code` | TEXT | Ontology xrefs | ICD-10 编码 |
| `umls_cui` | TEXT | Ontology xrefs | UMLS CUI（MedDRA 接驳）|
| `mondo_id` | TEXT | Ontology xrefs | MONDO 别名（EFO 主节点时）|

**EFO 主节点策略**：ChEMBL `drug_indications`、GWAS Catalog、Open Targets 均用 EFO ID，以 EFO 为主 Disease 节点；MONDO 和 MeSH 以 xref 别名属性或 `IS_SAME_AS` 边方式联通。

---

### 5. GOTerm（GO术语）

**主键**：`go_id`（如 `GO:0006915`）
**主来源**：GO（`go-basic.obo`，银层 `go.db` 中 `terms` 表）
**实际数量**：**48,251** 个活跃术语

| namespace | 数量 |
|-----------|------|
| biological_process | 30,840 |
| molecular_function | 12,825 |
| cellular_component | 4,586 |

**核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| `go_id` | TEXT PK | 主键 |
| `name` | TEXT | 术语名 |
| `namespace` | TEXT | biological_process / molecular_function / cellular_component |
| `definition` | TEXT | 术语定义 |
| `is_obsolete` | BOOL | 废弃术语（入KG时过滤掉）|

**层级**：`(GOTerm)-[:IS_A]->(GOTerm)` 边来自 `term_relations` 表（is_a / part_of / regulates）

---

### 6. Pathway（通路）

**主键**：`pathway_id`（如 `hsa05210` / `R-HSA-109581`）
**来源与数量**：

| 来源 | pathway 数量 | 蛋白-通路对数量 | 特点 |
|------|------------|----------------|------|
| KEGG（人类，hsa前缀）| **370** | 39,327（gene_pathways）| 高度整合；每条代表完整生物通路 |
| Reactome | **2,848** | 48,999（protein_pathways）| 粒度细（反应层级）；层级深 |

**核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| `pathway_id` | TEXT PK | 主键 |
| `name` | TEXT | 通路名称 |
| `source` | TEXT | `KEGG` / `Reactome` |
| `description` | TEXT | 描述（部分有）|
| `parent_id` | TEXT | 父通路 ID（Reactome 层级用）|

**两库不合并**：Reactome 层级精细（适合机制追踪），KEGG 整合度高（适合宏观查询），以 `source` 属性区分，同一通路通过 xref 互联。

---

### 7. SubcellularLocation（亚细胞定位）

**主键**：`location_name`（UniProt 控制词汇，如 `Nucleus`、`Mitochondrion`）
**主来源**：UniProt `annotations` 表（type=`LOCATION`，34,253 行）
**实际数量**：**~70** 个标准定位词（UniProt 亚细胞定位控制词表）

**核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| `location_name` | TEXT PK | 主键（即 UniProt 标准词汇）|
| `go_cc_id` | TEXT | 对应 GO:CC 术语（可选扩展）|

**设为节点的原因**：支持「所有线粒体蛋白」「所有膜蛋白」等高频图遍历查询；若仅作 Protein 属性则无法从 SubcellularLocation 方向遍历。

---

### 8. ECNumber（EC号）

**主键**：`ec_number`（4 级层级格式，如 `1.1.1.1`）
**主来源**：UniProt `proteins.ec_number`
**实际数量**：**~4,370** 个（人源酶，约占 UniProt 人源蛋白的 21.4%）

**核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| `ec_number` | TEXT PK | 主键 |
| `enzyme_class` | INT | 第1位：1=氧化还原 / 2=转移 / 3=水解 / 4=裂解 / 5=异构 / 6=连接 |
| `enzyme_name` | TEXT | 酶名（可从 KEGG/BRENDA 补充）|

---

### 9. Variant（变异/突变）

**主键**：`variant_id`（ClinVar variation_id 或 GWAS rsid，二选其一；有 rsID 时优先用 rsID）
**主来源**：ClinVar（`clinvar_variants` 表）+ GWAS Catalog（`gwas_associations` 表）
**全量数量**：ClinVar ~百万级；GWAS ~5万（p<5e-8 显著关联）

**入 KG 建议筛选**：
- ClinVar：`clinical_significance IN ('Pathogenic', 'Likely pathogenic')` → ~20-30万
- GWAS：`p_value < 5e-8`（全基因组显著性阈值）→ ~5万

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `variant_id` | TEXT PK | ClinVar `variation_id` / GWAS `variant_id` | 主键 |
| `rsid` | TEXT | ClinVar / GWAS | dbSNP rsID（统一接驳键）|
| `chromosome` | TEXT | ClinVar | 染色体 |
| `position` | INT | ClinVar | 基因组坐标（GRCh38）|
| `ref` / `alt` | TEXT | ClinVar | 参考/突变碱基 |
| `clinical_significance` | TEXT | ClinVar | Pathogenic / Likely pathogenic / VUS |
| `review_status` | TEXT | ClinVar | 审核等级（0-4星）|
| `source_db` | TEXT | — | `ClinVar` / `GWAS` / `ClinVar+GWAS` |

---

### 10. SideEffect（副作用）

**主键**：`meddra_id`（MedDRA PT 级别术语 ID）
**主来源**：SIDER（`sider_nlp_indications` 表，仅 NLP_indication 类型，5,110 行可用）
**辅来源**：DrugCentral 不良反应表

⚠️ **SIDER 已知问题**：`atc_codes` 字段 **100% NULL**（无 ATC 分类）；`freq_description` 频率描述不统一（文本碎片）；可用数据仅 `NLP_indication` 5,110 行。

**核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| `meddra_id` | TEXT PK | MedDRA CUI（主键）|
| `meddra_term` | TEXT | MedDRA PT（Preferred Term）|
| `meddra_type` | TEXT | PT / HLT / SOC（粒度级别）|

---

### 11. PDBEntry（PDB结构条目）

**主键**：`pdb_id`（4位字母数字，如 `1IEP`）
**主来源**：PDB 银层（`pdb_entries` + SIFTS 映射）
**实际数量**：SIFTS 覆盖 **234,434** 个 PDB 结构（对应 72,525 个 UniProt 蛋白）

⚠️ **已知银层缺陷**：`entry_ligands` 表 **为空（0行）** — 配体-结构共晶数据未入库，导致 `Compound→PDBEntry` 边当前无法建立（P2 待修复）

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `pdb_id` | TEXT PK | PDB | 主键 |
| `title` | TEXT | PDB | 结构标题 |
| `resolution_a` | REAL | PDB | 分辨率（Å；X-Ray/Cryo-EM）|
| `method` | TEXT | PDB | X-RAY / ELECTRON MICROSCOPY / NMR |
| `deposition_date` | TEXT | PDB | 提交日期 |
| `organism` | TEXT | PDB | 来源生物体 |
| `has_covalent_ligand` | BOOL | CovBinderInPDB（计算）| 是否含共价配体（来自 cov_structures）|

---

### 12. ClinicalTrial（临床试验）

**主键**：`nct_id`（如 `NCT00012345`）
**主来源**：ClinicalTrials.gov 银层（`ct_studies` 表）
**实际数量**：**439,658**（**全部为 INTERVENTIONAL 类型**；不含 Observational）

⚠️ **已知问题**：`phase` 字段 51% NULL（大量试验无明确期别）；药物名为自由文本（需通过 ChEMBL-NCT 对或 MeSH 接驳 Compound）

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `nct_id` | TEXT PK | ClinicalTrials | 主键 |
| `title` | TEXT | `ct_studies.official_title` | 标题 |
| `phase` | TEXT | `ct_studies.phase` | Phase 1/2/3/4 / NA（51% NULL）|
| `status` | TEXT | `ct_studies.overall_status` | Recruiting / Completed / Terminated 等 |
| `start_date` | TEXT | `ct_studies.start_date` | 开始日期 |
| `enrollment` | INT | `ct_studies.enrollment` | 计划入组人数 |

---

### 13. CellLine（细胞系）

**主键**：`depmap_id`（DepMap model ID，如 `ACH-000001`）
**主来源**：DepMap（`depmap_models` 表）
**实际数量**：1,907 总；建议**排除 133 Non-Cancerous 细胞系** → **1,774 癌细胞系**入 KG

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `depmap_id` | TEXT PK | DepMap | 主键 |
| `cell_line_name` | TEXT | DepMap | 常用名（如 A375）|
| `primary_disease` | TEXT | DepMap | 癌症类型（如 Melanoma）|
| `lineage` | TEXT | DepMap | 组织来源（如 SKIN）|
| `is_cancer` | BOOL | 计算 | `TRUE`（排除 133 Non-Cancerous）|
| `msi_status` | TEXT | DepMap | MSI（100% NULL，暂不可用）|

---

### 14. Antibody（抗体）

**主键**：`antibody_id`（Thera-SAbDab `ab_id` 或 SAbDab `pdb_id+chain` 组合）
**主来源**：Thera-SAbDab（治疗性抗体 ~2,200 条）+ SAbDab（结构抗体库 ~14,000 PDB 条目）
**辅来源**：IMGT（基因片段注释，通过 `USES_GERMLINE` 边关联）

⚠️ **已知问题**：
- Thera-SAbDab `targets.uniprot_id` **89% NULL**（抗原接驳信息缺失，散落在 `target_name` 文本字段）
- SAbDab `affinities.affinity_nm` 字段名含 "nm" 但**实际单位是 M（Molar）**，入库时必须 `×1e9` 转换
- Thera-SAbDab `conditions_approved/active` 含 `"na"` 字符串（需过滤，非标准 NULL）

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `antibody_id` | TEXT PK | Thera-SAbDab / SAbDab | 主键 |
| `name` | TEXT | Thera-SAbDab | 抗体名称 |
| `inn` | TEXT | Thera-SAbDab | 国际非专利名（INN）|
| `antibody_type` | TEXT | Thera-SAbDab | monoclonal / bispecific / nanobody / ADC |
| `heavy_chain_isotype` | TEXT | SAbDab / Thera-SAbDab | IgG1 / IgG4 / IgM 等 |
| `heavy_v_gene` | TEXT | SAbDab `chain_pairs.heavy_subclass` | VH 亚类（如 IGHV3），接驳 GermlineGene |
| `light_v_gene` | TEXT | SAbDab `chain_pairs.light_subclass` | VL 亚类（如 IGKV1）|
| `vhh` | BOOL | SAbDab `chain_pairs.l_chain` IS NULL | 是否 Nanobody（轻链缺失）|

---

### 15. ADC（抗体偶联药物）

**主键**：`adc_id`（ADCdb 内部 ID，格式 DRG0XXXXX）
**主来源**：ADCdb（全阶段管线覆盖）+ **DrugBank**（已批准/临床晚期高质量数据）
**实际数量**：ADCdb ~2,154（有效记录，94% 为 Investigative）；DrugBank 约 15-20 个已批准/Phase 2+ ADC

**数据来源分层策略**：

| 层级 | 来源 | 覆盖阶段 | 数据质量 | 用途 |
|------|------|---------|---------|------|
| Tier 1 | DrugBank (`drug_type=biotech` + ADC INN 命名特征) | 已批准 + 部分 Phase 2/3 | ⭐⭐⭐⭐⭐ | 完整属性（机制/描述/靶点/代谢）|
| Tier 2 | ADCdb Phase 1+ | Phase 1/2/3/已批准 | ⭐⭐⭐ | 管线状态 + 适应症 + NCT 关联 |
| Tier 3 | ADCdb Investigative | 临床前 | ⭐⭐（暂不入库）| 数量多但数据质量低，阶段一暂跳过 |

**合并策略**：以 ADCdb `adc_id` 为主键；通过 INN 名称匹配 DrugBank `drugbank_id`（DrugBank 已在 ADCdb `adcs.drugbank_id` 中存 21 条直接映射）。

⚠️ **ADCdb 已知问题（未变）**：FK 字段全 NULL、linkers/payload_targets 表为空、bioactivities 存 NCT 号而非活性数据。

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `adc_id` | TEXT PK | ADCdb | 主键（DRG0XXXXX）|
| `name` | TEXT | ADCdb / DrugBank | ADC 名称（如 Trastuzumab deruxtecan）|
| `drug_status` | TEXT | ADCdb | Approved / Phase 1/2/3 / Investigative |
| `dar` | REAL | ADCdb | Drug-to-Antibody Ratio（如 8.0）|
| `approval_info` | TEXT | ADCdb | 批准细节（如 "Approved (FDA): 2019-12-20"）|
| `drugbank_id` | TEXT | ADCdb / **DrugBank** | DrugBank ID（已批准 ADC 直接接驳）|
| `antibody_name` | TEXT | ADCdb | 抗体组分名（文本，FK 断联降级）|
| `payload_name` | TEXT | ADCdb | 有效载荷名（文本，FK 断联降级）|
| `linker_type` | TEXT | ADCdb | Cleavable / Non-cleavable |
| `target_name` | TEXT | ADCdb / **DrugBank** `drug_targets` | 靶抗原名（DrugBank 来源 UniProt 精确接驳）|
| **`description`** | TEXT | **DrugBank** | 药物描述文本（节点文本化；仅已批准 ADC 有值）|
| **`mechanism`** | TEXT | **DrugBank** | 作用机制文本（节点文本化）|

---

### 16. AMP（抗菌肽）

**主键**：`dramp_id`（如 `DRAMP00001`）
**主来源**：DRAMP 3.0
**实际数量**：**590**（注意：原估计"~3万"有误，银层 DRAMP 3.0 实际 590 条序列）

**独立节点理由**：AMP 是短肽（avg 25.7 aa），多为天然来源或合成，大部分无 UniProt 收录，与普通蛋白查询路径不同；少数有 UniProt 的通过 `ENCODED_BY` 边关联。

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `dramp_id` | TEXT PK | DRAMP | 主键 |
| `name` | TEXT | DRAMP | AMP 名称（如 Magainin-2）|
| `sequence` | TEXT | DRAMP | 氨基酸序列 |
| `length` | INT | DRAMP | 序列长度（aa）|
| `source_organism` | TEXT | DRAMP `source` | 来源生物（如 Xenopus laevis）|
| `activity_types` | TEXT[] | DRAMP `activity`（拆分）| [Antibacterial, Antifungal, Anti-Gram+, …]（多值，需拆分）|
| `linear_cyclic` | TEXT | DRAMP | Linear / Cyclic / Not included yet |
| `hemolytic_activity` | TEXT | DRAMP | 溶血活性（安全性指标）|
| `half_life` | TEXT | DRAMP `dramp_stability` | 半衰期（110条有稳定性数据）|

---

### 17. GermlineGene（胚系基因）🆕

**主键**：`allele`（IMGT 等位基因名，如 `IGHV3-23*01`）
**主来源**：IMGT（`germline_genes` 表，801 行）
**数量**：**801**（全部 0 NULL，数据完整度 100%）
**范围**：人类 IGH（522）/ IGK（142）/ IGL（137）V/D/J 区段

**核心属性**：

| 属性 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `allele` | TEXT PK | IMGT | 主键（如 `IGHV3-23*01`）|
| `gene` | TEXT | IMGT | 基因名（如 `IGHV3-23`，去等位基因后缀）|
| `gene_family` | TEXT | IMGT | 基因家族（如 `IGHV3`）—— **SAbDab 接驳键** |
| `chain_type` | TEXT | IMGT | IGH / IGK / IGL |
| `region` | TEXT | IMGT | V / D / J |
| `functional_status` | TEXT | IMGT `functional` | F（功能性 569）/ P（假基因 137）/ ORF（95）|
| `nt_length` | INT | IMGT | 序列长度（nt）|
| `imgt_accession` | TEXT | IMGT | IMGT 数据库登录号（溯源）|

**功能**：作为纯参考字典节点，通过 `(Antibody)-[:USES_GERMLINE]->(GermlineGene)` 边为抗体提供胚系基因注释锚点。

---

## 三、节点类型分组视图

```
【分子实体层】
  Compound ─── Compound:Degrader（子标签，PROTAC/MolecularGlue/LYTAC 等）
  Protein  ─── Gene
  Antibody ─── GermlineGene（参考字典）
           └── ADC（Antibody + Compound 复合体）
  AMP（短肽，独立）

【生物学注释层】
  GOTerm（三命名空间，BP/MF/CC）
  Pathway（KEGG 370 + Reactome 2,848，不合并）
  SubcellularLocation（~70 标准词汇）
  ECNumber（~4,370 人源酶）

【疾病表型层】
  Disease（EFO/MONDO/MeSH，~6万，EFO 为主节点）
  SideEffect（MedDRA PT，~5,110 NLP 记录）
  Variant（ClinVar pathogenic + GWAS 显著，~25-35万）

【结构与功能组学层】
  PDBEntry（234,434；entry_ligands 当前为空表）
  CellLine（1,774 癌细胞系，DepMap）

【临床层】
  ClinicalTrial（439,658，全 INTERVENTIONAL）
```

---

## 四、设计问题最终决策

| 问题 | **最终决策** | 理由 |
|------|------------|------|
| PROTAC/降解剂归类 | **`Compound:Degrader` 双标签，不独立节点** | 有 SMILES/InChIKey，本质是化合物；独立节点造成 TARGETS/DEGRADES 语义割裂；TPDdb 无 inchikey 则先计算再合并 |
| Gene 是否独立节点 | **独立 Gene 节点（Ensembl + Entrez 双键）** | ClinVar 用 Entrez gene_id / GWAS 用 gene symbol / DepMap 用 gene symbol，三库均以基因为单位而非蛋白 |
| EFO vs MONDO 疾病重叠 | **EFO 为主节点，MONDO 作 `mondo_id` 别名属性** | ChEMBL/GWAS/Open Targets 均用 EFO；MONDO 以 xref 属性保留接驳能力 |
| Compound 数量控制 | **ChEMBL 全量 2.4M 入库** | UniChem 等其他库接驳需要；可按 `max_phase` 过滤查询；存储成本可接受 |
| CovBinderInPDB 归类 | **Compound 属性**（`is_covalent=true`），不独立节点 | SMILES→InChIKey 计算后可合并入 Compound；独立节点增加接驳复杂度 |
| ADC FK 全 NULL | **保留 ADC 节点但降级**：文本属性 + 名称匹配接驳 | 数据质量有限，入库但标注 `data_quality: low`；等 ADCdb 修复后再升级 |
| AMP 规模 | **590 条（非原估 ~3万）** | DRAMP 3.0 银层实际数量；原估计为草案错误，已更正 |
| SAbDab affinity_nm 单位 | **入库时强制 `×1e9` 转换为 nM** | 原字段名含"nm"但单位为 M（Molar），是银层数据质量问题，必须在 ETL 层修正 |
| GermlineGene 是否入 KG | **全量入库（801 行）** | 体量极小；作为 Antibody 胚系注释的标准锚点；未来等 CDR 注释工具补全后升级到等位基因精度 |
| DepMap 依赖性阈值 | **`gene_effect ≤ -1.0` 入 KG**（原银层已过滤 ≤-0.5）| 原始 17.5M 行；-0.5 仍过大；-1.0 为强依赖，控制边规模 |

---

## 五、数据库 → 节点类型对照表（含属性贡献）

| 数据库 | 产出新节点 | 补充属性到 | 主要边 | 设计状态 |
|--------|-----------|-----------|--------|---------|
| UniProt | **Protein**（主库）| — | `LOCATED_IN`, `HAS_EC`, `ORTHOLOG_OF` | ✅ |
| GO | **GOTerm** | Protein（`ANNOTATED_WITH` 边）| `IS_A`(GOTerm) | ✅ |
| STRING | — | Protein（PPI 边来源）| `INTERACTS_WITH` | ✅ |
| KEGG | **Pathway**（KEGG部分） | — | `PARTICIPATES_IN`(KEGG) | ✅ |
| Reactome | **Pathway**（Reactome部分）| — | `PARTICIPATES_IN`(Reactome), `IS_A`(Pathway) | ✅ |
| ChEMBL | **Compound**（主库）| — | `TARGETS`（主力）, `HAS_INDICATION`, `TESTED_IN` | ✅ |
| BindingDB | — | Compound（`TARGETS` 边补充）| `TARGETS`（补充）| ✅ |
| UniChem | — | Compound（drugbank_id/chebi_id 等 ID 别名）| — | ✅ |
| PubChem | — | Compound（`pubchem_cid` 别名）| — | ✅ |
| Ontology | **Disease** | — | `IS_A`(Disease) | ✅ |
| ClinVar | **Variant**（主库） | Gene | `CAUSES`, `HAS_VARIANT` | ✅ |
| GWAS | **Variant**（共用）| — | `ASSOCIATED_WITH`(Variant→Disease) | ✅ |
| Open Targets | — | Gene-Disease 关联分数 | `ASSOCIATED_WITH`(Gene→Disease) | ✅ |
| DrugCentral | — | Compound（`drugcentral_id` + 批准信息）| `HAS_INDICATION`（补充）, `HAS_SIDE_EFFECT`（补充）| ✅ |
| SIDER | **SideEffect** | — | `HAS_SIDE_EFFECT`（NLP 来源，5,110条）| ✅ |
| PDB | **PDBEntry** | — | `HAS_STRUCTURE`(Protein→PDB via SIFTS) | ✅ |
| DepMap | **CellLine** | — | `HAS_DEPENDENCY`(CellLine→Gene) | ✅ |
| ClinicalTrials | **ClinicalTrial** | — | `TESTED_IN`, `STUDIES` | ✅ |
| Thera-SAbDab | **Antibody**（治疗性）| — | `HAS_INDICATION`(Antibody→Disease) | ✅ |
| SAbDab | **Antibody**（结构信息补充）| Antibody（VH/VL 亚类属性）| `TARGETS`(Antibody→Protein), `HAS_STRUCTURE`(Antibody→PDB), `USES_GERMLINE` | ✅ |
| IMGT | **GermlineGene** | Antibody（V基因家族属性）| 被 `USES_GERMLINE` 引用 | ✅ |
| ADCdb | **ADC**（降级）| — | `COMPOSED_OF`, `CARRIES`（文本匹配）| ✅（降级）|
| PROTAC-DB | — | **Compound:Degrader** 子标签 + 属性 | `DEGRADES` | ✅ |
| TPDdb | — | **Compound:Degrader**（补充）+ `tpd_diseases` → Disease | `DEGRADES`（补充）, `HAS_INDICATION`(Degrader→Disease) | ✅ |
| CovBinderInPDB | — | Compound（`is_covalent`, `reactive_group` 属性）| `COVALENTLY_TARGETS` | ✅ |
| DRAMP | **AMP**（590条）| — | `ENCODED_BY`(AMP→Protein，有UniProt的AMP）| ✅ |
