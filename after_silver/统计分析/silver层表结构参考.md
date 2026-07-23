# 银层表结构参考（金层设计用）

> 列名、类型均来自实际 SQLite `PRAGMA table_info` 查询，100% 准确。
> 版本：2026-03-18


---

## uniprot.db

### annotations　（357,656 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `accession` | TEXT |  | 所属蛋白质的 UniProt 登录号 |
| `type` | TEXT |  | 注释类型（GO/pathway/disease/subcell…） |
| `value` | TEXT |  | 注释内容值 |

### features　（739,735 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `accession` | TEXT |  |  |
| `type` | TEXT |  | 功能区类型（Domain/Active site…） |
| `description` | TEXT |  | 功能区描述 |
| `start_pos` | INTEGER |  | 序列起始位置（1-based） |
| `end_pos` | INTEGER |  | 序列终止位置（1-based） |

### proteins　（20,416 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `accession` | TEXT | ✓ | UniProt 登录号（主键，如 P12345） |
| `entry_type` | TEXT |  | 条目类型：Swiss-Prot(reviewed) / TrEMBL(unreviewed) |
| `gene_name` | TEXT |  | 主要基因名（如 EGFR） |
| `protein_name` | TEXT |  | 推荐蛋白质全名 |
| `organism` | TEXT |  | 物种名称 |
| `ec_number` | TEXT |  | EC 酶活性编号 |
| `sequence` | TEXT |  | 氨基酸序列（单字母码） |
| `seq_length` | INTEGER |  | 序列长度（残基数） |
| `mass_dalton` | INTEGER |  | 分子量（Da） |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |
| `updated_at` | TEXT |  | 记录最后更新时间 |

### xrefs　（2,412,082 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `accession` | TEXT |  |  |
| `db_name` | TEXT |  | 外部数据库名称 |
| `external_id` | TEXT |  | 在外部数据库中的 ID |
| `properties` | TEXT |  | 额外属性 |


---

## go.db

### protein_annotations　（1,597,004 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `uniprot_acc` | TEXT |  | UniProt 登录号 |
| `go_id` | TEXT |  | GO 术语 ID |
| `evidence_code` | TEXT |  | 证据代码（IDA/IEA/ISS…） |
| `aspect` | TEXT |  | GO 分支：P(BP)/F(MF)/C(CC) |
| `is_not` | INTEGER |  | 是否为否定注释（NOT） |
| `qualifier` | TEXT |  | 限定词（enables/involved_in…） |
| `assigned_by` | TEXT |  | 注释来源机构 |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### term_relations　（73,004 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `child_id` | TEXT | ✓ | 子术语 GO ID |
| `parent_id` | TEXT | ✓ | 父术语 GO ID |
| `relation_type` | TEXT | ✓ | 关系类型（is_a/part_of…） |

### terms　（48,251 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `go_id` | TEXT | ✓ | GO 术语 ID（如 GO:0008150） |
| `name` | TEXT |  | 术语名称 |
| `namespace` | TEXT |  | 命名空间：BP/MF/CC |
| `definition` | TEXT |  | 术语定义文本 |
| `is_obsolete` | INTEGER |  | 是否已废弃（1=是） |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |


---

## kegg.db

### compounds　（19,571 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `kegg_id` | TEXT | ✓ | KEGG 化合物 ID（如 C00031） |
| `name` | TEXT |  |  |

### drugs　（12,771 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `kegg_id` | TEXT | ✓ |  |
| `name` | TEXT |  |  |

### gene_xrefs　（48,713 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `kegg_gene_id` | TEXT | ✓ |  |
| `db_name` | TEXT | ✓ | 外部数据库名 |
| `external_id` | TEXT | ✓ | 外部数据库 ID |

### genes　（24,252 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `kegg_gene_id` | TEXT | ✓ | KEGG 基因 ID（如 hsa:1956） |
| `gene_symbol` | TEXT |  | 基因符号 |
| `definition` | TEXT |  | 基因功能描述 |

### pathway_genes　（39,327 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `pathway_id` | TEXT | ✓ | KEGG 通路 ID |
| `gene_id` | TEXT | ✓ | KEGG 基因 ID |

### pathways　（370 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `kegg_id` | TEXT | ✓ | KEGG 通路 ID（如 hsa00010） |
| `name` | TEXT |  |  |
| `description` | TEXT |  |  |
| `class` | TEXT |  | 通路大类 |
| `subclass` | TEXT |  | 通路子类 |


---

## chembl.db

### activities　（19,219,343 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `activity_id` | INTEGER | ✓ | 活性记录唯一 ID |
| `molecule_chembl_id` | TEXT |  | 化合物 ChEMBL ID |
| `target_chembl_id` | TEXT |  | 靶点 ChEMBL ID |
| `assay_chembl_id` | TEXT |  | 实验 ChEMBL ID |
| `doc_chembl_id` | TEXT |  | 文献 ChEMBL ID |
| `standard_type` | TEXT |  | 活性类型（IC50/Ki/Kd/EC50…） |
| `standard_relation` | TEXT |  | 比较关系（=/>/<=） |
| `standard_value` | REAL |  | 标准化活性数值 |
| `standard_units` | TEXT |  | 标准化单位（nM/uM…） |
| `confidence_score` | INTEGER |  | 靶点置信度分（0-9） |
| `data_validity_comment` | TEXT |  | 数据质量标注 |

### compounds　（2,431,025 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `chembl_id` | TEXT | ✓ | ChEMBL 化合物 ID（主键） |
| `pref_name` | TEXT |  | 首选药物名称 |
| `max_phase` | INTEGER |  | 最高临床阶段（0-4，4=已上市） |
| `molecule_type` | TEXT |  | 分子类型（Small molecule/Antibody…） |
| `canonical_smiles` | TEXT |  | 规范 SMILES 结构式 |
| `standard_inchi_key` | TEXT |  | 标准 InChIKey |

### drug_indications　（55,442 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `drugind_id` | INTEGER | ✓ | 适应症记录 ID |
| `molecule_chembl_id` | TEXT |  |  |
| `max_phase_for_ind` | REAL |  | 该适应症最高临床阶段 |
| `mesh_id` | TEXT |  | MeSH 疾病 ID |
| `mesh_heading` | TEXT |  | MeSH 疾病名称 |
| `efo_id` | TEXT |  | EFO 本体 ID |
| `efo_term` | TEXT |  | EFO 疾病术语名 |

### nct_to_chembl　（147,579 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `nct_id` | TEXT | ✓ | ClinicalTrials 注册号 |
| `molecule_chembl_id` | TEXT | ✓ |  |
| `drugind_id` | INTEGER |  |  |
| `mesh_heading` | TEXT |  |  |
| `efo_term` | TEXT |  |  |

### target_uniprot　（14,367 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `target_chembl_id` | TEXT | ✓ | ChEMBL 靶点 ID |
| `uniprot_accession` | TEXT | ✓ | 对应 UniProt 登录号 |
| `component_type` | TEXT |  | 组分类型 |

### targets　（15,598 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `chembl_id` | TEXT | ✓ | ChEMBL 靶点 ID |
| `pref_name` | TEXT |  | 靶点首选名称 |
| `target_type` | TEXT |  | 靶点类型（SINGLE PROTEIN…） |
| `organism` | TEXT |  | 靶点所属物种 |
| `tax_id` | INTEGER |  | NCBI 分类学 ID |


---

## opentargets.db

### associations　（2,273,717 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `target_id` | TEXT | ✓ |  |
| `disease_id` | TEXT | ✓ |  |
| `overall_score` | REAL |  | 综合靶点↔疾病关联评分（0-1） |
| `genetic_score` | REAL |  | 遗传证据分 |
| `somatic_score` | REAL |  | 体细胞突变证据分 |
| `drug_score` | REAL |  | 药物证据分 |
| `literature_score` | REAL |  | 文献证据分 |
| `rna_score` | REAL |  | 转录组证据分 |
| `animal_score` | REAL |  | 动物模型证据分 |

### diseases　（46,960 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `disease_id` | TEXT | ✓ | 疾病 ID（EFO/MONDO/Orphanet…） |
| `name` | TEXT |  |  |
| `description` | TEXT |  |  |
| `therapeutic_areas` | TEXT |  | 治疗领域（JSON 列表） |
| `parents` | TEXT |  | 父疾病 ID（JSON 列表） |

### drug_mechanisms　（504,216 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `chembl_id` | TEXT | ✓ | 药物 ChEMBL ID |
| `drug_name` | TEXT |  | 药物名称 |
| `target_id` | TEXT | ✓ | 靶点 Ensembl ID |
| `action_type` | TEXT | ✓ | 作用类型（INHIBITOR/AGONIST…） |
| `mechanism_of_action` | TEXT |  | 作用机制描述 |

### evidence　（9,730,623 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `target_id` | TEXT |  |  |
| `disease_id` | TEXT |  |  |
| `datasource_id` | TEXT |  | 证据来源数据库（GWAS/ClinVar…） |
| `score` | REAL |  | 单条证据评分 |
| `pmids` | TEXT |  | 相关 PubMed IDs（JSON） |
| `extra` | TEXT |  | 额外原始字段（JSON） |

### targets　（78,725 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `ensembl_id` | TEXT | ✓ | Ensembl 基因 ID |
| `symbol` | TEXT |  | 基因符号 |
| `biotype` | TEXT |  | 基因生物学类型 |
| `description` | TEXT |  |  |
| `approved_name` | TEXT |  | HGNC 批准的基因全名 |


---

## reactome.db

### gene_pathways　（341,492 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `ensembl_id` | TEXT | ✓ | Ensembl 基因 ID |
| `pathway_id` | TEXT | ✓ | Reactome 通路 ID |
| `evidence_code` | TEXT |  | 证据代码 |

### pathway_go_terms　（1,015 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `pathway_id` | TEXT | ✓ | Reactome 通路 ID |
| `go_id` | TEXT | ✓ | 对应 GO 术语 ID |

### pathway_relations　（2,864 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `parent_id` | TEXT | ✓ | 父通路 ID |
| `child_id` | TEXT | ✓ | 子通路 ID |

### pathways　（2,848 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `pathway_id` | TEXT | ✓ | Reactome 通路 ID（如 R-HSA-109582） |
| `name` | TEXT |  |  |
| `is_disease` | INTEGER |  | 是否为疾病通路（1=是） |
| `summation` | TEXT |  | 通路功能描述摘要 |

### protein_pathways　（48,999 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `uniprot_acc` | TEXT | ✓ | UniProt 登录号 |
| `pathway_id` | TEXT | ✓ | Reactome 通路 ID |
| `evidence_code` | TEXT |  | 证据代码（TAS/IEA…） |


---

## clinvar.db

### variant_citations　（0 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `variation_id` | INTEGER | ✓ |  |
| `pmid` | INTEGER | ✓ | 引用文献 PubMed ID |

### variant_conditions　（5,722,913 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `variation_id` | INTEGER | ✓ |  |
| `condition_name` | TEXT |  | 疾病/表型名称 |
| `condition_id` | TEXT | ✓ | 疾病 ID（MedGen/OMIM…） |
| `condition_source` | TEXT |  | 疾病 ID 来源库 |
| `clinical_significance` | TEXT |  | 临床意义（Pathogenic/Benign…） |
| `clinsig_simple` | INTEGER |  | 简化临床意义（P/LP/VUS/LB/B） |

### variants　（4,417,666 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `variation_id` | INTEGER | ✓ | ClinVar 变异 ID（主键） |
| `name` | TEXT |  |  |
| `variant_type` | TEXT |  | 变异类型（SNV/Indel/CNV…） |
| `gene_symbol` | TEXT |  | 所在基因名 |
| `ncbi_gene_id` | INTEGER |  | NCBI 基因 ID |
| `chromosome` | TEXT |  | 染色体编号 |
| `pos_start` | INTEGER |  | 基因组起始坐标（GRCh38） |
| `pos_stop` | INTEGER |  | 基因组终止坐标 |
| `ref_allele` | TEXT |  | 参考等位基因 |
| `alt_allele` | TEXT |  | 替代等位基因 |
| `rs_id` | INTEGER |  | dbSNP rsID |
| `origin` | TEXT |  | 变异来源（germline/somatic…） |
| `review_status` | TEXT |  | 审核状态文本 |
| `review_stars` | INTEGER |  | ClinVar 星级（0-4） |
| `num_submitters` | INTEGER |  | 提交来源数量 |
| `last_evaluated` | TEXT |  | 最后评估日期 |
| `variant_type_std` | TEXT |  | 标准化变异类型 |


---

## bindingdb.db

### ligands　（1,225,569 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `inchi_key` | TEXT | ✓ | InChIKey（主键） |
| `smiles` | TEXT |  | SMILES 结构式 |
| `name` | TEXT |  |  |
| `pubchem_cid` | INTEGER |  | PubChem CID |
| `chembl_id` | TEXT |  | ChEMBL ID |

### measurements　（2,864,730 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `measurement_id` | INTEGER | ✓ | 测量记录 ID（主键） |
| `ligand_inchi_key` | TEXT |  | 配体 InChIKey |
| `target_uniprot` | TEXT |  | 靶点 UniProt ID |
| `assay_type` | TEXT |  | 实验类型（Ki/IC50/Kd/EC50） |
| `value_nm` | REAL |  | 活性值（nM） |
| `value_unit` | TEXT |  | 原始单位 |
| `value_qualifier` | TEXT |  | 比较符（=/>/< 等） |
| `ph` | REAL |  | 实验 pH |
| `temp_c` | REAL |  | 实验温度（°C） |
| `pmid` | INTEGER |  | 文献 PubMed ID |
| `doi` | TEXT |  | 文献 DOI |
| `data_source` | TEXT |  | 数据来源标注 |

### targets　（7,522 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `uniprot_id` | TEXT | ✓ | UniProt 登录号（主键） |
| `target_name` | TEXT |  | 靶点名称 |
| `organism` | TEXT |  | 靶点所属物种 |


---

## string.db

### interactions　（13,715,404 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `protein_a` | TEXT | ✓ | 互作蛋白 A 的 STRING ID |
| `protein_b` | TEXT | ✓ | 互作蛋白 B 的 STRING ID |
| `combined_score` | INTEGER |  | 综合互作置信度（0-1000） |
| `score_neighborhood` | INTEGER |  | 基因组邻近性评分 |
| `score_neighborhood_tr` | INTEGER |  | 基因组邻近性评分（转移） |
| `score_fusion` | INTEGER |  | 基因融合评分 |
| `score_cooccurrence` | INTEGER |  | 系统发育共现评分 |
| `score_homology` | INTEGER |  | 同源性评分 |
| `score_coexpression` | INTEGER |  | 共表达评分 |
| `score_coexpression_tr` | INTEGER |  | 共表达评分（转移） |
| `score_experiments` | INTEGER |  | 实验证据评分 |
| `score_experiments_tr` | INTEGER |  | 实验证据评分（转移） |
| `score_database` | INTEGER |  | 数据库注释评分 |
| `score_database_tr` | INTEGER |  | 数据库注释评分（转移） |
| `score_textmining` | INTEGER |  | 文本挖掘评分 |
| `score_textmining_tr` | INTEGER |  | 文本挖掘评分（转移） |

### protein_aliases　（3,889,207 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `string_id` | TEXT | ✓ |  |
| `alias` | TEXT | ✓ | 别名（基因名/UniProt…） |
| `source` | TEXT | ✓ | 别名来源数据库 |

### proteins　（19,699 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `string_id` | TEXT | ✓ | STRING 蛋白 ID |
| `preferred_name` | TEXT |  | 首选蛋白/基因名 |
| `protein_size` | INTEGER |  | 蛋白序列长度 |
| `annotation` | TEXT |  | 蛋白功能简述 |


---

## unichem.db

### sources　（19 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `src_id` | INTEGER | ✓ | UniChem 数据源编号 |
| `name` | TEXT |  |  |
| `name_long` | TEXT |  | 数据库全称 |
| `description` | TEXT |  |  |

### xrefs　（130,296,591 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `uci` | INTEGER |  | UniChem 通用化合物 ID |
| `src_id` | INTEGER | ✓ | 数据源编号 |
| `external_id` | TEXT | ✓ | 在外部数据库中的 ID |
| `assignment` | INTEGER |  | 映射方式 |


---

## ontology.db

### hierarchy　（298,451 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `child_id` | TEXT | ✓ | 子术语 ID |
| `parent_id` | TEXT | ✓ | 父术语 ID |
| `relation_type` | TEXT | ✓ | 关系类型（subClassOf/part_of…） |

### synonyms　（521,461 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `term_id` | TEXT | ✓ | 所属术语 ID |
| `synonym` | TEXT | ✓ | 同义词文本 |
| `scope` | TEXT |  | 同义词类型（EXACT/BROAD/NARROW…） |

### terms　（161,505 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `term_id` | TEXT | ✓ | 本体术语 ID（EFO/MONDO/MeSH） |
| `source` | TEXT |  | 来源本体（EFO/MONDO/MeSH） |
| `name` | TEXT |  | 术语名称 |
| `definition` | TEXT |  | 术语定义文本 |
| `is_obsolete` | INTEGER |  | 是否已废弃（1=是） |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### xrefs　（114,847 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `term_id` | TEXT | ✓ | 所属术语 ID |
| `xref_id` | TEXT | ✓ | 外部交叉引用 ID（如 OMIM:605555） |


---

## gwas.db

### associations　（1,064,375 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `assoc_id` | INTEGER | ✓ | 关联记录 ID（主键） |
| `pubmed_id` | TEXT |  |  |
| `trait_name` | TEXT |  | 关联性状名称 |
| `efo_id` | TEXT |  |  |
| `rsid` | TEXT |  |  |
| `risk_allele` | TEXT |  |  |
| `chr_id` | TEXT |  |  |
| `chr_pos` | INTEGER |  |  |
| `mapped_gene` | TEXT |  |  |
| `context` | TEXT |  |  |
| `risk_af` | REAL |  |  |
| `p_value` | REAL |  |  |
| `pvalue_mlog` | REAL |  |  |
| `or_beta` | REAL |  |  |
| `ci_95` | TEXT |  |  |

### studies　（7,591 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `pubmed_id` | TEXT | ✓ | 研究文献 PubMed ID |
| `first_author` | TEXT |  | 第一作者 |
| `pub_date` | TEXT |  | 发表日期 |
| `journal` | TEXT |  | 期刊名称 |
| `title` | TEXT |  | 文章标题 |
| `sample_size` | TEXT |  | 总样本量 |
| `platform` | TEXT |  | 基因型平台 |

### traits　（20,047 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `efo_id` | TEXT | ✓ | EFO 性状 ID |
| `trait_name` | TEXT |  | 性状/疾病名称 |
| `uri` | TEXT |  | EFO 术语 URI |


---

## drugcentral.db

### adverse_events　（1,014,462 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `struct_id` | INTEGER |  |  |
| `meddra_term` | TEXT |  | MedDRA 不良事件术语 |
| `meddra_code` | TEXT |  | MedDRA 编码 |
| `llr` | REAL |  | 对数似然比（信号强度） |
| `llr_threshold` | REAL |  | LLR 显著性阈值 |
| `drug_ae` | INTEGER |  | 药物-不良事件对标识 |
| `case_count` | INTEGER |  | FAERS 报告案例数 |
| `subgroup` | TEXT |  | 患者亚组 |

### drug_target_interactions　（41,956 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `struct_id` | INTEGER |  |  |
| `target_id` | INTEGER |  | 靶点内部 ID |
| `gene` | TEXT |  | 基因名 |
| `uniprot_id` | TEXT |  | 靶点 UniProt ID |
| `act_type` | TEXT |  | 活性类型（IC50/Ki…） |
| `act_value` | REAL |  | 活性数值 |
| `act_unit` | TEXT |  | 活性单位 |
| `moa` | INTEGER |  | 是否为主要作用机制（1=是） |
| `moa_ref` | TEXT |  | MoA 参考来源 |
| `action_type` | TEXT |  | 药物作用类型 |
| `organism` | TEXT |  | 靶点物种 |

### drugs　（9,990 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `struct_id` | INTEGER | ✓ | DrugCentral 化合物内部 ID（主键） |
| `name` | TEXT |  |  |
| `cas_rn` | TEXT |  | CAS 注册号 |
| `smiles` | TEXT |  |  |
| `inchi` | TEXT |  |  |
| `inchikey` | TEXT |  | InChIKey |
| `mw` | REAL |  | 分子量（g/mol） |
| `logp` | REAL |  | LogP 脂溶性 |
| `formula` | TEXT |  | 分子式 |
| `inn_id` | INTEGER |  | INN ID |

### indications　（84,614 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `struct_id` | INTEGER |  |  |
| `concept_name` | TEXT |  | 适应症/副作用概念名称 |
| `umls_cui` | TEXT |  | UMLS 概念 ID |
| `snomed_cid` | INTEGER |  | SNOMED CT 概念 ID |
| `snomed_name` | TEXT |  | SNOMED CT 疾病名 |
| `concept_id` | INTEGER |  | 适应症概念内部 ID |
| `relationship` | TEXT |  | 关联类型（indication/contraindication…） |

### pharmacology　（18,284 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `struct_id` | INTEGER |  |  |
| `property_type` | TEXT |  | 药代属性类型（Cmax/t1/2/AUC…） |
| `property_value` | TEXT |  | 属性数值 |
| `reference_type` | TEXT |  | 来源类型 |
| `reference_id` | TEXT |  | 来源引用 ID |

### xrefs　（164,460 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `struct_id` | INTEGER |  |  |
| `id_type` | TEXT |  | 外部 ID 类型（ChEMBL/DrugBank…） |
| `identifier` | TEXT |  | 外部 ID 值 |


---

## sider.db

### drugs　（1,459 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `cid` | INTEGER | ✓ | PubChem CID（主键） |
| `name` | TEXT |  |  |
| `atc_codes` | TEXT |  |  |

### indications　（16,204 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `cid` | INTEGER |  |  |
| `umls_cui_drug` | TEXT |  | 药物 UMLS CUI |
| `concept_name` | TEXT |  | 适应症/副作用概念名称 |
| `meddra_cui` | TEXT |  | MedDRA 适应症 CUI |
| `detection_method` | TEXT |  | 来源检测方法 |

### side_effect_freq　（154,507 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `cid` | INTEGER |  |  |
| `meddra_cui` | TEXT |  | MedDRA CUI |
| `meddra_name` | TEXT |  | MedDRA 不良事件名称 |
| `freq_lower` | REAL |  | 报告频率下界（0-1） |
| `freq_upper` | REAL |  | 报告频率上界（0-1） |
| `placebo_freq` | INTEGER |  | 安慰剂组频率 |
| `freq_description` | TEXT |  | 频率文字描述（common/rare…） |

### side_effects　（163,206 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `cid` | INTEGER |  |  |
| `umls_cui_drug` | TEXT |  | 药物 UMLS CUI |
| `meddra_cui` | TEXT |  | MedDRA 不良事件 CUI |
| `meddra_name` | TEXT |  | MedDRA 不良事件名称 |


---

## pdb.db

### chain_uniprot　（1,933,954 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `pdb_id` | TEXT |  |  |
| `chain_id` | TEXT |  | PDB 链 ID（A/B/C…） |
| `uniprot_id` | TEXT |  | 对应 UniProt 登录号（SIFTS 映射） |
| `res_beg` | INTEGER |  | 链中起始残基编号 |
| `res_end` | INTEGER |  | 链中终止残基编号 |
| `sp_beg` | INTEGER |  | UniProt 序列起始位置 |
| `sp_end` | INTEGER |  | UniProt 序列终止位置 |

### entries　（250,359 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `pdb_id` | TEXT | ✓ | PDB 结构 ID（主键，4字符） |
| `title` | TEXT |  | 晶体结构标题 |
| `deposited_date` | TEXT |  | 沉积日期 |
| `resolution` | REAL |  | 分辨率（Å） |
| `method` | TEXT |  | 实验方法（X-RAY/NMR/CRYO-EM…） |
| `entry_type` | TEXT |  | 结构类型 |
| `organism_raw` | TEXT |  | 来源物种原始文本 |

### entry_ligands　（0 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `pdb_id` | TEXT |  |  |
| `ccd_id` | TEXT |  | 配体 CCD 代码 |

### ligands　（49,660 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `ccd_id` | TEXT | ✓ | 化学组分字典代码（主键，如 ATP） |
| `name` | TEXT |  |  |
| `formula` | TEXT |  | 分子式 |
| `formula_weight` | REAL |  | 分子量 |
| `smiles` | TEXT |  | SMILES 结构式 |
| `inchi` | TEXT |  |  |
| `inchikey` | TEXT |  |  |
| `component_type` | TEXT |  | 组分类型（NON-POLYMER…） |


---

## depmap.db

### cell_lines　（1,959 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `model_id` | TEXT | ✓ | DepMap 细胞系内部 ID（主键） |
| `ccle_name` | TEXT |  | CCLE 细胞系名称 |
| `cell_line_name` | TEXT |  | 通用细胞系名称 |
| `primary_disease` | TEXT |  | 原发疾病类型 |
| `lineage` | TEXT |  | 细胞系谱系（来源组织） |
| `lineage_subtype` | TEXT |  | 谱系亚型 |
| `msi_status` | TEXT |  | 微卫星不稳定性状态 |
| `growth_pattern` | TEXT |  | 生长模式（Adherent/Suspension…） |

### gene_dependency　（2,181,796 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `model_id` | TEXT |  |  |
| `gene_symbol` | TEXT |  |  |
| `entrez_id` | INTEGER |  |  |
| `probability` | REAL |  | 基因依赖概率（0-1） |

### gene_effect　（2,035,543 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `model_id` | TEXT |  |  |
| `gene_symbol` | TEXT |  |  |
| `entrez_id` | INTEGER |  |  |
| `effect_score` | REAL |  | CRISPR 基因效应评分（负值=依赖性强） |

### gene_expression　（17,499,682 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `model_id` | TEXT |  |  |
| `gene_symbol` | TEXT |  |  |
| `entrez_id` | INTEGER |  |  |
| `tpm_log1p` | REAL |  | 基因表达量（log1p TPM） |


---

## clinicaltrials.db

### conditions　（771,116 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `nct_id` | TEXT |  |  |
| `name` | TEXT |  |  |
| `downcase_name` | TEXT |  | 疾病名称小写版 |

### interventions　（429,381 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `nct_id` | TEXT |  |  |
| `intervention_type` | TEXT |  | 干预类型（Drug/Biological/Device…） |
| `name` | TEXT |  |  |
| `name_lower` | TEXT |  | 干预名称小写版 |
| `description` | TEXT |  |  |

### mesh_terms　（5,416,740 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `nct_id` | TEXT |  |  |
| `mesh_category` | TEXT |  | MeSH 分类（condition/intervention） |
| `mesh_term` | TEXT |  | MeSH 标准术语 |
| `downcase_mesh_term` | TEXT |  | MeSH 术语小写版 |

### studies　（439,658 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `nct_id` | TEXT | ✓ | ClinicalTrials 注册号（主键） |
| `brief_title` | TEXT |  | 试验简短标题 |
| `overall_status` | TEXT |  | 试验状态（Recruiting/Completed…） |
| `phase` | TEXT |  | 临床阶段（Phase 1/2/3/4） |
| `study_type` | TEXT |  | 研究类型（Interventional/Observational） |
| `enrollment` | INTEGER |  | 入组人数 |
| `start_date` | TEXT |  | 试验开始日期 |
| `completion_date` | TEXT |  | 试验完成日期 |
| `last_updated` | TEXT |  | 最后更新日期 |


---

## pubchem.db

### compounds　（0 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `cid` | INTEGER | ✓ | PubChem 化合物 ID（主键） |
| `inchikey` | TEXT |  | InChIKey 结构标识符 |
| `preferred_name` | TEXT |  | 首选化合物名称 |

### mesh_pharmacology　（89,375 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `cid` | INTEGER | ✓ |  |
| `mesh_heading` | TEXT | ✓ | MeSH 药理学分类标题 |
| `mesh_heading_lower` | TEXT |  | MeSH 标题小写版 |

### synonyms　（116,181,481 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `cid` | INTEGER |  |  |
| `name` | TEXT |  |  |
| `name_lower` | TEXT |  | 同义词小写版 |


---

## therasabdab.db

### antibodies　（1,133 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `inn_name` | TEXT |  | INN 抗体名称（如 trastuzumab） |
| `inn_name_lower` | TEXT |  | INN 名称小写版 |
| `format` | TEXT |  | 抗体形式（mAb/bispecific/ADC…） |
| `heavy_chain_isotype` | TEXT |  | 重链同型（IgG1/IgG4…） |
| `light_chain_isotype` | TEXT |  | 轻链同型（kappa/lambda） |
| `source_species` | TEXT |  | 来源物种（human/humanized…） |
| `highest_phase` | TEXT |  | 最高临床阶段 |
| `est_status` | TEXT |  | 上市状态 |
| `conditions_approved` | TEXT |  | 已批准适应症 |
| `conditions_active` | TEXT |  | 活跃临床试验适应症 |
| `target_raw` | TEXT |  | 原始靶点文本 |
| `year_recommended` | TEXT |  | INN 推荐年份 |

### sequences　（2,533 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `antibody_id` | INTEGER |  |  |
| `chain_type` | TEXT |  |  |
| `sequence` | TEXT |  |  |
| `cdr1` | TEXT |  |  |
| `cdr2` | TEXT |  |  |
| `cdr3` | TEXT |  |  |
| `germline_v` | TEXT |  |  |

### structures　（442 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `antibody_id` | INTEGER |  |  |
| `pdb_id` | TEXT |  | PDB 结构 ID（主键） |
| `chain_codes` | TEXT |  |  |
| `si_pct` | INTEGER |  |  |
| `has_antigen` | INTEGER |  |  |
| `resolution_a` | REAL |  | 分辨率（Å） |

### targets　（1,283 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `antibody_id` | INTEGER |  |  |
| `target_name` | TEXT |  | 靶点名称 |
| `target_lower` | TEXT |  |  |
| `uniprot_id` | TEXT |  | UniProt 登录号（主键） |
| `gene_symbol` | TEXT |  |  |


---

## sabdab.db

### affinities　（1,307 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `chain_pair_id` | INTEGER |  |  |
| `pdb_id` | TEXT |  |  |
| `affinity_nm` | REAL |  |  |
| `delta_g_kcalmol` | REAL |  |  |
| `method` | TEXT |  |  |
| `temperature_k` | REAL |  |  |

### antigens　（19,612 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `chain_pair_id` | INTEGER |  |  |
| `pdb_id` | TEXT |  |  |
| `antigen_chain` | TEXT |  |  |
| `antigen_type` | TEXT |  |  |
| `antigen_name` | TEXT |  |  |
| `antigen_name_lower` | TEXT |  |  |
| `antigen_species` | TEXT |  |  |
| `antigen_het_name` | TEXT |  |  |

### chain_pairs　（19,979 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `pdb_id` | TEXT |  |  |
| `h_chain` | TEXT |  |  |
| `l_chain` | TEXT |  |  |
| `heavy_species` | TEXT |  |  |
| `light_species` | TEXT |  |  |
| `heavy_subclass` | TEXT |  |  |
| `light_subclass` | TEXT |  |  |
| `light_ctype` | TEXT |  |  |

### structures　（10,566 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `pdb_id` | TEXT | ✓ | PDB 结构 ID（主键） |
| `deposition_date` | TEXT |  | PDB 沉积日期 |
| `resolution_a` | REAL |  | 分辨率（Å） |
| `r_free` | REAL |  | R-free 值（结构质量指标） |
| `r_factor` | REAL |  | R-factor 值 |
| `method` | TEXT |  | 实验方法 |
| `compound` | TEXT |  | PDB 化合物描述 |
| `short_header` | TEXT |  | PDB 简短标题 |
| `scfv` | INTEGER |  | 是否为 scFv 形式 |
| `engineered` | INTEGER |  | 是否为人工改造抗体 |
| `pmid` | TEXT |  | 关联文献 PubMed ID |


---

## imgt.db

### germline_genes　（801 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `allele` | TEXT |  | 等位基因名（如 IGHV1-2*02） |
| `gene` | TEXT |  | 基因名（如 IGHV1-2） |
| `gene_family` | TEXT |  | 基因家族（如 IGHV1） |
| `chain_type` | TEXT |  | 链类型（IGH/IGK/IGL/TRA/TRB…） |
| `region` | TEXT |  | 区域（V/D/J/C） |
| `functional` | TEXT |  | 功能性状态（F/ORF/P） |
| `nt_sequence` | TEXT |  | 核苷酸序列 |
| `nt_gapped` | TEXT |  | 含 IMGT 空格的核苷酸序列 |
| `nt_length` | INTEGER |  | 序列长度（nt） |
| `imgt_accession` | TEXT |  | IMGT 数据库登录号 |
| `source_file` | TEXT |  | 来源原始文件名 |


---

## protacdb.db

### e3_ligand_bioactivities　（117 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `e3_id` | INTEGER |  |  |
| `uniprot_id` | TEXT |  |  |
| `target_name` | TEXT |  |  |
| `ic50_nm` | REAL |  |  |
| `ec50_nm` | REAL |  |  |
| `kd_nm` | REAL |  |  |
| `ki_nm` | REAL |  |  |
| `article_doi` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### e3_ligands　（107 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `e3_id` | INTEGER | ✓ | E3 配体化合物 ID（主键） |
| `name` | TEXT |  |  |
| `smiles` | TEXT |  |  |
| `inchikey` | TEXT |  |  |
| `inchi` | TEXT |  |  |
| `mw` | REAL |  |  |
| `formula` | TEXT |  |  |
| `pubchem_cid` | TEXT |  |  |
| `chembl_id` | TEXT |  |  |
| `bindingdb_id` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### linkers　（2,749 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `linker_id` | INTEGER | ✓ |  |
| `smiles` | TEXT |  |  |
| `smiles_r` | TEXT |  | 含 R 基团标记的 SMILES |
| `inchikey` | TEXT |  |  |
| `inchi` | TEXT |  |  |
| `mw` | REAL |  |  |
| `xlogp3` | REAL |  |  |
| `tpsa` | REAL |  |  |
| `hba` | INTEGER |  |  |
| `hbd` | INTEGER |  |  |
| `rotatable_bonds` | INTEGER |  |  |
| `heavy_atoms` | INTEGER |  |  |
| `ring_count` | INTEGER |  |  |
| `formula` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### protac_bioactivities　（9,380 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `protac_id` | INTEGER |  |  |
| `uniprot_id` | TEXT |  | 靶蛋白 UniProt ID |
| `target_name` | TEXT |  |  |
| `e3_ligase` | TEXT |  | E3 连接酶名称 |
| `pdb_id` | TEXT |  |  |
| `dc50_nm` | REAL |  | DC50（降解浓度，nM） |
| `dmax_pct` | REAL |  | Dmax（最大降解率，%） |
| `ic50_target_nm` | REAL |  | 靶蛋白 IC50（nM） |
| `ec50_target_nm` | REAL |  |  |
| `kd_target_nm` | REAL |  | 靶蛋白 Kd（nM） |
| `ic50_e3_nm` | REAL |  | E3 配体 IC50（nM） |
| `kd_e3_nm` | REAL |  |  |
| `ic50_cellular_nm` | REAL |  | 细胞水平 IC50（nM） |
| `ec50_cellular_nm` | REAL |  |  |
| `pampa_papp` | REAL |  | PAMPA 渗透性 |
| `caco2_a2b_papp` | REAL |  | Caco-2 A→B 渗透性 |
| `article_doi` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### protacs　（6,107 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `protac_id` | INTEGER | ✓ | PROTAC-DB 化合物 ID（主键） |
| `name` | TEXT |  |  |
| `smiles` | TEXT |  |  |
| `inchikey` | TEXT |  |  |
| `inchi` | TEXT |  |  |
| `mw` | REAL |  | 分子量 |
| `xlogp3` | REAL |  | XLogP3 脂溶性 |
| `tpsa` | REAL |  | 拓扑极性表面积（Å²） |
| `hba` | INTEGER |  | 氢键受体数 |
| `hbd` | INTEGER |  | 氢键供体数 |
| `rotatable_bonds` | INTEGER |  | 可旋转键数 |
| `heavy_atoms` | INTEGER |  | 重原子数 |
| `ring_count` | INTEGER |  | 环数 |
| `formula` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### warhead_bioactivities　（1,461 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `warhead_id` | INTEGER |  |  |
| `uniprot_id` | TEXT |  |  |
| `target_name` | TEXT |  |  |
| `ic50_nm` | REAL |  |  |
| `ec50_nm` | REAL |  |  |
| `kd_nm` | REAL |  |  |
| `ki_nm` | REAL |  |  |
| `article_doi` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### warheads　（570 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `warhead_id` | INTEGER | ✓ | 弹头化合物 ID（主键） |
| `name` | TEXT |  |  |
| `smiles` | TEXT |  |  |
| `inchikey` | TEXT |  |  |
| `inchi` | TEXT |  |  |
| `mw` | REAL |  |  |
| `formula` | TEXT |  |  |
| `pubchem_cid` | TEXT |  |  |
| `chembl_id` | TEXT |  |  |
| `bindingdb_id` | TEXT |  | BindingDB ID |
| `source_file` | TEXT |  | 来源原始文件名 |


---

## tpddb.db

### tpd_bioactivities　（26,636 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `tpd_id` | TEXT |  |  |
| `degrader_type` | TEXT |  |  |
| `activity_type` | TEXT |  | 活性类型（DC50/Dmax/IC50…） |
| `target_symbols` | TEXT |  | 靶蛋白基因名（多个逗号分隔） |
| `target_ids` | TEXT |  |  |
| `cell_line` | TEXT |  | 实验细胞系 |
| `activity_raw` | TEXT |  | 原始活性字符串 |
| `activity_value` | REAL |  | 解析后数值 |
| `activity_unit` | TEXT |  | 活性单位 |
| `semi_quant` | TEXT |  | 半定量符号（+/++/+++） |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### tpd_compounds　（27,905 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `tpd_id` | TEXT | ✓ | TPDdb 化合物 ID（主键） |
| `tpd_name` | TEXT |  | 化合物名称 |
| `synonyms` | TEXT |  | 同义词 |
| `smiles` | TEXT |  |  |
| `formula` | TEXT |  |  |
| `degrader_type` | TEXT |  | 降解剂类型（MolecularGlue/PROTAC/LYTAC…） |
| `subtype` | TEXT |  | 子类型 |
| `target_symbol` | TEXT |  | 靶蛋白基因名 |
| `target_id` | TEXT |  | 靶蛋白 ID |
| `ligase` | TEXT |  | 招募的 E3 连接酶 |
| `source` | TEXT |  | 数据来源文献 |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### tpd_diseases　（99,899 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `tpd_id` | TEXT |  |  |
| `disease_name` | TEXT |  | 相关疾病名称 |
| `icd11_code` | TEXT |  | ICD-11 疾病编码 |
| `orphanet_id` | TEXT |  | Orphanet 罕见病 ID |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### tpd_pdb_structures　（175 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `tpd_id` | TEXT |  |  |
| `pdb_id` | TEXT |  |  |
| `description` | TEXT |  | 结构描述 |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |


---

## covbinderinpdb.db

### cov_binders　（2,042 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `ccd_code` | TEXT | ✓ |  |
| `name` | TEXT |  |  |
| `smiles` | TEXT |  |  |
| `inchikey` | TEXT |  |  |
| `reactive_group` | TEXT |  | 活性基团类型 |
| `mechanism` | TEXT |  | 共价结合机制 |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### cov_modifications　（7,375 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `pdb_id` | TEXT |  |  |
| `chain_id` | TEXT |  | 被修饰残基所在链 ID |
| `target_uniprot` | TEXT |  | 被修饰蛋白 UniProt ID |
| `target_gene` | TEXT |  | 被修饰蛋白基因名 |
| `residue_type` | TEXT |  | 被修饰残基类型（Cys/Ser/Lys…） |
| `residue_number` | TEXT |  | 残基序列编号 |
| `ccd_code` | TEXT |  | 共价配体 CCD 代码 |
| `warhead_class` | TEXT |  | 弹头化学类别 |
| `modification_type` | TEXT |  | 修饰类型（covalent_inhibitor/probe…） |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### cov_structures　（3,555 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `pdb_id` | TEXT | ✓ |  |
| `resolution_a` | REAL |  | 结构分辨率（Å） |
| `method` | TEXT |  |  |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |


---

## camp.db

### amp_activities　（50 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `camp_id` | TEXT |  |  |
| `activity_type` | TEXT |  | 活性类型（抗菌/抗真菌/抗病毒…） |
| `gram_nature` | TEXT |  | 革兰氏染色特性（+/-/both） |
| `target_info` | TEXT |  | 靶标生物信息 |
| `hemolytic_info` | TEXT |  | 溶血活性信息 |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### amp_sequences　（25 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `camp_id` | TEXT | ✓ | CAMP 序列 ID（主键） |
| `name` | TEXT |  |  |
| `sequence` | TEXT |  |  |
| `length` | INTEGER |  | 氨基酸序列长度 |
| `source_organism` | TEXT |  | 来源生物体 |
| `is_synthetic` | INTEGER |  | 是否为合成/化学修饰肽（1=是） |
| `pubmed_id` | TEXT |  | 文献 PubMed ID |
| `validated` | TEXT |  | 是否经过实验验证 |
| `comment` | TEXT |  | 备注信息 |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |


---

## dramp.db

### dramp_patents　（805 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `dramp_id` | TEXT |  |  |
| `sequence` | TEXT |  |  |
| `length` | INTEGER |  |  |
| `name` | TEXT |  |  |
| `source` | TEXT |  |  |
| `activity` | TEXT |  |  |
| `patent_no` | TEXT |  | 专利号 |
| `patent_type` | TEXT |  | 专利类型 |
| `pub_date` | TEXT |  | 专利公开日期 |
| `title` | TEXT |  |  |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### dramp_sequences　（590 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `dramp_id` | TEXT | ✓ | DRAMP 序列 ID（主键） |
| `sequence` | TEXT |  |  |
| `length` | INTEGER |  |  |
| `name` | TEXT |  |  |
| `uniprot` | TEXT |  | 对应 UniProt 登录号 |
| `family` | TEXT |  | 肽家族分类 |
| `gene` | TEXT |  | 编码基因名 |
| `source` | TEXT |  |  |
| `activity` | TEXT |  | 活性描述（多类型逗号分隔） |
| `pdb_id` | TEXT |  |  |
| `hemolytic_activity` | TEXT |  | 溶血活性描述 |
| `linear_cyclic` | TEXT |  | 结构类型（Linear/Cyclic/Branched） |
| `cytotoxicity` | TEXT |  | 细胞毒性描述 |
| `pubmed_id` | TEXT |  | 文献 PubMed ID |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |

### dramp_stability　（110 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `dramp_id` | TEXT |  |  |
| `sequence` | TEXT |  |  |
| `name` | TEXT |  |  |
| `half_life` | TEXT |  | 半衰期数值及单位 |
| `stab_type` | TEXT |  | 稳定性测试类型 |
| `assay` | TEXT |  | 实验体系描述 |
| `activity` | TEXT |  |  |
| `version_tag` | TEXT |  | 数据版本标签（如 2026_03） |


---

## adcdb.db

### adc_bioactivities　（602 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `adc_id` | TEXT |  |  |
| `assay_type` | TEXT |  | 实验类型（in vitro/in vivo/PK…） |
| `cell_line` | TEXT |  | 实验细胞系 |
| `value_text` | TEXT |  | 原始活性文本 |
| `value_num` | REAL |  | 解析后数值 |
| `unit` | TEXT |  |  |
| `nct_number` | TEXT |  | 关联临床试验编号 |
| `source_file` | TEXT |  | 来源原始文件名 |

### adc_indications　（2,446 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `id` | INTEGER | ✓ | 自增主键 |
| `adc_id` | TEXT |  |  |
| `indication` | TEXT |  | 适应症名称 |
| `indication_lower` | TEXT |  | 适应症小写版 |
| `clinical_status` | TEXT |  | 临床状态 |

### adcs　（2,159 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `adc_id` | TEXT | ✓ | ADCdb 内部 ADC ID（主键） |
| `adc_name` | TEXT |  | ADC 药物名称 |
| `brand_name` | TEXT |  | 商品名 |
| `drug_status` | TEXT |  | 研发状态（approved/clinical…） |
| `approval_info` | TEXT |  | 上市批准信息 |
| `dar` | REAL |  | 药抗比（Drug-to-Antibody Ratio） |
| `antibody_id` | TEXT |  | 关联抗体 ID → adcdb.antibodies |
| `antigen_id` | TEXT |  | 关联抗原 ID → adcdb.antigens |
| `payload_id` | TEXT |  | 关联载药 ID → adcdb.payloads |
| `linker_id` | TEXT |  | 关联连接子 ID → adcdb.linkers |
| `payload_target_id` | TEXT |  | 载药靶点 ID → adcdb.payload_targets |
| `organizations` | TEXT |  | 研发机构 |
| `synonyms` | TEXT |  |  |
| `drugbank_id` | TEXT |  | DrugBank ID |
| `pubchem_sid` | TEXT |  | PubChem Substance ID |
| `source_file` | TEXT |  | 来源原始文件名 |

### antibodies　（247 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `antibody_id` | TEXT | ✓ | 关联抗体 ID |
| `name` | TEXT |  |  |
| `subtype` | TEXT |  | 抗体亚型 |
| `heavy_chain_seq` | TEXT |  | 重链氨基酸序列 |
| `light_chain_seq` | TEXT |  | 轻链氨基酸序列 |
| `chembl_id` | TEXT |  | ChEMBL ID |
| `source_file` | TEXT |  | 来源原始文件名 |

### antigens　（10 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `antigen_id` | TEXT | ✓ |  |
| `name` | TEXT |  |  |
| `gene_name` | TEXT |  | 抗原基因名 |
| `ncbi_gene_id` | TEXT |  | NCBI 基因 ID |
| `uniprot_id` | TEXT |  |  |
| `protein_family` | TEXT |  | 蛋白质家族 |
| `aa_sequence` | TEXT |  | 抗原氨基酸序列 |
| `source_file` | TEXT |  | 来源原始文件名 |

### linkers　（0 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `linker_id` | TEXT | ✓ |  |
| `name` | TEXT |  |  |
| `linker_type` | TEXT |  | 连接子类型（cleavable/non-cleavable） |
| `cleavable` | INTEGER |  | 是否可切割（1=是） |
| `inchikey` | TEXT |  |  |
| `pubchem_cid` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### payload_targets　（0 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `target_id` | TEXT | ✓ |  |
| `name` | TEXT |  |  |
| `gene_name` | TEXT |  |  |
| `ncbi_gene_id` | TEXT |  |  |
| `uniprot_id` | TEXT |  |  |
| `source_file` | TEXT |  | 来源原始文件名 |

### payloads　（3 行）

| 列名 | 类型 | PK | 说明 |
|------|------|----|------|
| `payload_id` | TEXT | ✓ |  |
| `name` | TEXT |  |  |
| `mechanism` | TEXT |  | 载药作用机制（DNA damage/tubulin…） |
| `mol_formula` | TEXT |  | 分子式 |
| `mol_weight` | REAL |  | 分子量 |
| `pubchem_cid` | TEXT |  |  |
| `inchikey` | TEXT |  |  |
| `logp` | REAL |  | LogP |
| `source_file` | TEXT |  | 来源原始文件名 |

