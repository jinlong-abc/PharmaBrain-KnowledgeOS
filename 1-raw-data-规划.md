# 项目总体目标
    希望整理好的生信数据库赋能生物医药研发（作为llm、agent的外接知识库），采用奖章架构，铜层希望全面原始，银层是事实层整理出几张好的sql（星形架构等）
    目标是是方便金层的构建，金层不需要现在开始后续会全面整理银层的表之后再规划铜层可以多下载些冗余些
    凡是金层将来可能用到的数据，必须先在银层建表，再让金层读银层。

---

# 构建状态总览

| 数据库                    | 铜层           | 银层             | 阶段总结 |
|---------------------------|----------------|------------------|----------|
| UniProt                   | ✅              | ✅                | ✅        |
| GO                        | ✅              | ✅                | —        |
| KEGG                      | ✅              | ✅                | —        |
| ChEMBL                    | ✅              | ✅                | ✅        |
| Open Targets              | ✅              | ✅                | —        |
| Reactome                  | ✅              | ✅                | —        |
| ClinVar                   | ✅              | ✅                | ✅        |
| BindingDB                 | ✅              | ✅                | ✅        |
| STRING                    | ✅              | ✅                | ✅        |
| UniChem                   | ✅              | 🔄 重建中        | ✅        |
| Ontology (EFO+MONDO+MeSH) | ✅              | ✅                | —        |
| GWAS Catalog              | ✅              | ✅                | —        |
| DrugCentral               | ✅              | ✅                | ✅        |
| SIDER                     | ✅              | ✅                | ✅        |
| PDB（索引）                 | ✅              | ⚠️ entries修复中 | —        |
| DepMap                    | ✅              | ✅                | —        |
| ClinicalTrials            | ✅              | ✅                | —        |
| PubChem                   | ✅              | 🔄 运行中        | —        |
| Thera-SAbDab              | ✅              | ✅                | ✅        |
| SAbDab                    | ✅              | ✅                | ✅        |
| IMGT                      | ✅              | ✅                | ✅        |
| ADCdb                     | ✅              | ✅                | —        |
| PROTAC-DB 3.0             | ✅              | ✅                | —        |
| TPDdb                     | ✅              | ✅                | —        |
| CovalentInDB 2.0          | ❌ 服务器 down  | ❌                | —        |
| CovBinderInPDB            | ✅              | ✅                | —        |
| DRAMP 3.0                 | ✅              | ✅                | —        |
| CAMP / CAMPR4             | 🔄 爬取中（~2h） | 🔲               | —        |
| APD3                      | ❌ 服务器 down  | ❌                | —        |
| ictrp                     | ✅自己下载who   | ✅                |          |
---

# 所需原始数据

## 1. 蛋白质与生物学核心 (Proteomics & Biology)

    /uniprot/202603/   ✅ 已构建
        uniprot_sprot_human.dat.gz：人类精选蛋白（核心两万条，含功能、亚细胞定位）。
        uniprot_idmapping_human.dat.gz：关键映射表（对齐 Ensembl, RefSeq, PDB, ChEMBL）。
        alphafold_human_v4/：(可选) 存储人类蛋白的 PDB/mmCIF 结构预测。
        在 UniProt 解析时，务必提取 EC Number (酶学委员会编号)。
        价值：它是连接"蛋白"与"生化反应"的逻辑桥梁。如果一个蛋白的名字变了，EC Number 通常不会变。

    /go/202603/   ✅ 已构建
        go-basic.obo：GO 术语的层级树（父子关系）。
        goa_human.gaf.gz：人类蛋白与 GO 术语的注释关联。

    /string/202603/   ✅ 已构建
        9606.protein.links.full.v12.0.txt.gz：全量 PPI + 7 类子评分（neighborhood/fusion/
            cooccurrence/homology/coexpression/experiments/database/textmining + combined）。
        9606.protein.info.v12.0.txt.gz：蛋白基本信息（STRING ID → 基因名 + 描述）。
        9606.protein.aliases.v12.0.txt.gz：ID 映射表（→ UniProt/Ensembl/HGNC，银层桥接关键）。
        9606.protein.physical.links.full.v12.0.txt.gz：物理直接互作子集（铜层备用）。
        9606.protein.enrichment.terms.v12.0.txt.gz：GO/KEGG 富集注释（铜层备用）。
        银层：proteins / protein_aliases / interactions（1371万行，combined_score索引）
        接驳：protein_aliases(UniProt_AC) → uniprot.db / chembl.db / bindingdb.db
        价值：金层构建PPI网络，GNN/图分析基础，副作用预测（靶点周边蛋白）


## 2. 化合物与药化深度 (Small Molecules & MedChem)

    /chembl/v34/   ✅ 已构建
        chembl_34_sqlite.tar.gz：全量药化事实（活性、靶点、文献）。
        银层：compounds / targets / target_uniprot / activities（1921万行，含confidence_score）
              / drug_indications

    /bindingdb/202603/   ✅ 已构建
        BindingDB_All.tsv.zip：精准亲和力数据（Ki/Kd/IC50/EC50），支持 SAR 分析。
        BindingDB_All_2D.sdf.zip：全量 2D 结构（铜层备用）。
        BindingDB_All_3D.sdf.zip：全量 3D 结构（铜层备用）。
        银层：ligands（122万）/ targets（7522）/ measurements（286万行）
        接驳：ligands.chembl_id → chembl.db；targets.uniprot_id → uniprot.db/string.db

    /unichem/202603/   ✅ 已构建（银层 🔄 重建中：原进程中断，已清除重跑）
        source.tsv.gz：来源注册表（src_id → 数据库名称，~50行）。
        reference.tsv.gz：全量跨库映射（UCI ↔ SRC_ID ↔ COMPOUND_ID，约2亿行，1.4GB）。
        pair_chembl_chebi.txt.gz：ChEMBL↔ChEBI 直接对照（解决Reactome↔ChEMBL断层）。
        pair_chembl_pubchem.txt.gz：ChEMBL↔PubChem 直接对照。
        pair_chembl_drugbank.txt.gz：ChEMBL↔DrugBank 直接对照。
        pair_chebi_pubchem.txt.gz：ChEBI↔PubChem 直接对照。
        pair_chembl_pdb.txt.gz：ChEMBL↔PDB 配体对照。
        pair_chembl_drugcentral.txt.gz：ChEMBL↔DrugCentral 直接对照。
        银层：sources / xrefs（1408万行，过滤保留10个关键src_id）
        价值：药化 Agent 的"翻译官"，任意两库化合物ID互转桥梁

    /pubchem/202603/   🔲 待构建（优先级 P2）
        compound_summary.ext.gz：亿级分子的基本物理化学性质。
        synonyms.gz：别名库（Agent 识别不同药物称呼的核心）。
        注：与ChEMBL/BindingDB高度重叠，优先级低于其他库


## 3. 抗体模态 (Antibody Modality)

    三库分工：Thera-SAbDab（治疗性抗体药物）+ SAbDab（全PDB抗体结构）+ IMGT（胚系基因标准）
    三库关系：IMGT 提供 V/D/J 基因参考 → ANARCI 对 Thera-SAbDab 序列注释 → SAbDab 补全结构分辨率

    /therasabdab/202603/   ✅ 已构建
        TheraSAbDab_SeqStruc_OnlineDownload.csv（必下，~640KB）：
            治疗性抗体全量清单，含序列/靶点/临床状态/结构相似度链接。
        sabdab_summary_all.tsv（必下，~8MB）：
            SAbDab 全量 PDB 抗体结构摘要，20,778行；同时为 SAbDab adapter 复用。
        银层：antibodies(1133) / sequences(2533) / targets(1283) / structures(442)
        待补充：ANARCI 注释回写 vh_gene/vl_gene/cdr 字段（依赖 IMGT 库完成后）

    /sabdab/202603/   🔲 待构建（铜层文件已存在于 therasabdab/202603/）
        数据来源：https://opig.stats.ox.ac.uk/webapps/sabdab-sabpred/sabdab/summary/all/
        核心策略：sabdab_summary_all.tsv 已在 Thera-SAbDab bronze 阶段下载，SAbDab adapter
                  直接复用该文件，不重复下载（bronze.py 读 therasabdab/ 目录下的文件路径）。

        【铜层文件】
        sabdab_summary_all.tsv（复用，已存在）：
            20,778 行，含 pdb_id / Hchain / Lchain / resolution / r_free / antigen_type /
            antigen_name / antigen_species / heavy_subclass / light_subclass /
            affinity / delta_g / affinity_method / scfv / engineered / pmid 等。
            覆盖范围：PDB 中所有已标注的抗体结构（不限于治疗性抗体）。

        【银层设计】
        structures（PDB 抗体结构索引，来自 sabdab_summary_all.tsv）：
            pdb_id（PK）/ resolution_a / r_free / deposition_date / scfv / engineered / pmid
            意义：补全 Thera-SAbDab structures 表里分辨率/结构质量字段（已通过 _enrich_structures 回写）。

        chains（链级信息，一行一条链）：
            id / pdb_id / chain_type（H/L）/ chain_id / species / subclass / ctype
            分析：重链 subclass（IGHG1/IGHG4...）+ 轻链 ctype（kappa/lambda）是抗体工程关键属性。

        antigens（抗原注释，一行一个抗原）：
            id / pdb_id / antigen_chain / antigen_type（protein/peptide/hapten/nucleic-acid/saccharide）/
            antigen_name / antigen_species / antigen_uniprot
            意义：抗原类型决定抗体的应用场景（蛋白靶点 vs 多糖 vs 小分子）。

        affinities（亲和力数据）：
            id / pdb_id / affinity_nm / delta_g_kcalmol / method / temperature_k
            注：仅部分结构有热力学数据（~15%），单独建表避免 structures 表大量 NULL。

        【接驳汇总】
            structures.pdb_id → therasabdab.db structures.pdb_id（治疗抗体结构的扩展信息）
            chains.species + subclass → imgt.db germline_genes（链级胚系基因分类）
            antigens.antigen_uniprot → uniprot.db proteins（抗原靶点蛋白注释）
            structures.pdb_id → pdb.db entries（PDB 通用结构索引）
        价值：完整的抗体结构空间索引；区别于 Thera-SAbDab（覆盖非治疗性抗体，科研用途更广）

    /imgt/202603/   🔲 待构建
        数据来源：https://www.imgt.org/download/V-QUEST/IMGT_V-QUEST_reference_dataset_for_your_species/Homo_sapiens/
        核心策略：只下载人类（Homo sapiens）V/D/J 胚系基因 FASTA，体积极小（合计 ~3MB）。
                  这是抗体 CDR 注释工具 ANARCI 的底层参考数据库，也是抗体人源化评估的标准。

        【铜层下载文件（全部必下，Homo sapiens 子集）】
        IGHV.fasta（~200KB）：重链可变区胚系基因，~80 个等位基因（IGHV1-2*01 等）。
        IGKV.fasta（~150KB）：κ 轻链可变区胚系基因，~70 个等位基因。
        IGLV.fasta（~150KB）：λ 轻链可变区胚系基因，~70 个等位基因。
        IGHD.fasta（~20KB）：重链多样性区段基因，~30 个等位基因（CDR-H3 多样性来源）。
        IGHJ.fasta（~10KB）：重链连接区基因，~10 个等位基因。
        IGKJ.fasta（~5KB）：κ 轻链连接区基因，~5 个等位基因。
        IGLJ.fasta（~5KB）：λ 轻链连接区基因，~7 个等位基因。

        【不下载的文件】
        小鼠/兔/骆驼等其他物种：当前仅关注人类治疗性抗体。
        IGHC/IGKC/IGLC（恒定区）：CDR 注释不需要恒定区，CDR 位置由 V 基因框架决定。
        TCR 基因（TRxV/TRxD/TRxJ）：T 细胞受体，当前不在抗体建模范围内。

        【银层设计】
        germline_genes（胚系基因表）：
            gene_id（PK，如 "IGHV1-2"）/ allele（如 "IGHV1-2*02"）/
            chain_type（IGH/IGK/IGL）/ region（V/D/J）/
            functional（F=functional / P=pseudogene / ORF）/
            nt_sequence（核苷酸序列）/ aa_sequence（氨基酸序列）/
            cdr1_aa_start / cdr1_aa_end /    ←── 仅 V 基因有 CDR1/2 位置
            cdr2_aa_start / cdr2_aa_end      ←── CDR3 跨越 V/D/J，不在此标注
            约 300-400 行（全部等位基因）。

        【ANARCI 注释流程（gold 层触发）】
        1. 读取 Thera-SAbDab sequences 表的 vh_sequence / vl_sequence
        2. 调用 ANARCI（pip install anarci）对每条序列做 IMGT 编号
        3. 输出：vh_gene / vl_gene（V 基因分配）/ CDR-H1/H2/H3 / CDR-L1/L2/L3 坐标
        4. 反写 Thera-SAbDab sequences 表对应字段（当前均为 NULL）

        【接驳汇总】
            germline_genes.allele → therasabdab.db sequences.vh_gene / vl_gene（ANARCI注释结果）
            germline_genes.allele → sabdab.db chains.subclass（结构库链级胚系分类）
        价值：CDR 识别与抗体区域标注的标准参考；人源化程度评分的基础（V 基因相似度）；
              使 Thera-SAbDab 中 1133 个治疗抗体的 CDR 字段从 NULL 变为有值


## 4. 逻辑、通路与机制 (Pathways & Systems Biology)

    /kegg/202603/   ✅ 已构建
        pathway_hsa_list.txt：人类通路目录。
        kgml/：存储每个通路的 KGML 文件（用于构建 Graph 的拓扑结构）。

    /reactome/v88/   ✅ 已构建
        ReactomePathways.txt：精细的人类信号转导路径。
        Ensembl2Reactome.txt：基因到路径的直接映射。


## 5. 临床、安全与证据枢纽 (Clinical, Safety & Evidence)

    /open_targets/v2602/   ✅ 已构建
        targets/, diseases/, drugs/：三大核心实体的元数据。
        evidence/：(按 source 分类) 收集所有遗传、临床、突变证据。
        associationByOverallDirect/：预计算的得分（Agent 判断关联强度的金标准）。

    /clinvar/202603/   ✅ 已构建
        variant_summary.txt.gz：突变致病性事实（核心，GRCh38过滤后441万变异）。
        submission_summary.txt.gz：各提交者独立判断（铜层备用）。
        variation_allele.txt.gz：AlleleID↔VariationID 映射（铜层备用）。
        gene_specific_summary.txt：每基因致病变异统计。
        cross_references.txt：跨库ID映射（铜层备用）。
        var_citation.txt：变异→PubMed 引用。
        银层：variants（441万，含review_stars/variant_type_std）
              / variant_conditions（572万，含clinsig_simple）/ variant_citations
        接驳：variants.rs_id → GWAS Catalog；condition_id(MONDO) → ontology.db

    /drugcentral/202603/   🔄 构建中（优先级 P1）
        数据来源：https://unmtid-dbs.net/download/（2026-03 核查）
        注：数据截至 2023-11，DrugCentral 每年更新 1-2 次，关注官网新版本

        【铜层下载文件】
        drugcentral.dump.11012023.sql.gz（根目录，1.4GB）：
            完整 PostgreSQL dump，包含所有表和关系，是最权威、最完整的数据来源。
            采用流式文本扫描解析 COPY 块（不需要安装 PostgreSQL）。
            indications / pharmacology / xrefs / faers 仅存在于 dump 中，无 TSV 替代。
            新版发布时（文件名含日期），在 _DUMP_CANDIDATES 头部追加文件名即可。
        drug.target.interaction.tsv.gz（DrugCentral/2021_09_01/，0.8MB）：
            DTI 的扁平 TSV 导出（含 MoA、act_value、action_type 等关键列）。
            比从 dump 里重组 act_table_full 更方便直接读取，且版本稳定。
            dump 不可用时作为 DTI 的回退数据源。
        structures.smiles.tsv（DrugCentral/2021_09_01/，1.1MB）：
            药物结构（SMILES / InChI / InChIKey / 分子量）。
            dump 不可用时作为 drugs 表的回退数据源。
        注：FAERS 数据仅在 dump 内，无独立 TSV；SDF 结构文件体积大不下载。

        【银层设计】
        drugs（核心药物表，来自 dump.structures 或 structures.smiles.tsv）：
            struct_id（PK）/ name / cas_rn / smiles / inchi / inchikey / mw / logp /
            formula / inn_id
            意义：struct_id 是 DrugCentral 的全局主键，贯穿所有其他表。
            接驳：inchikey → unichem.db xrefs / chembl.db compounds（结构层面三向对齐）

        drug_target_interactions（药物-靶点互作，来自 dump.act_table_full 或 DTI TSV）：
            id / struct_id / target_id / gene / uniprot_id /
            act_type / act_value / act_unit / moa / moa_ref / action_type / organism
            意义：DrugCentral 只收录上市药物且经人工审核，可信度远高于 ChEMBL 候选化合物。
            moa=1 + action_type（INHIBITOR/AGONIST/ANTAGONIST）是其他库没有的独家信息。
            接驳：uniprot_id → uniprot.db / string.db / bindingdb.db

        indications（药物适应症，仅来自 dump.omop_relationship）：
            id / struct_id / concept_name / umls_cui / snomed_cid / snomed_name /
            concept_id / relationship（indication / contraindication）
            意义：同时含 UMLS/SNOMED/OMOP 四套编码，是整个知识图谱里最丰富的临床术语桥梁。
            接驳：umls_cui / snomed_name → ontology.db synonyms（疾病名称标准化）
                  concept_name → sider.db indications（两个标签来源交叉验证）

        adverse_events（不良事件，来自 dump.faers）：
            id / struct_id / meddra_term / meddra_code / llr / llr_threshold /
            drug_ae / case_count
            意义：llr（log likelihood ratio）是统计显著性量化，比报告频次更有意义。
            drug_ae=1 表示通过显著性检验——是金层"副作用 Agent"的核心过滤字段。
            区别 SIDER：FAERS 是真实世界自发报告（敏感，有噪音）；
                        SIDER 来自药物说明书（权威，但只报告已知副作用）。
            接驳：meddra_code → sider.db side_effects.meddra_cui（双视角交叉）

        pharmacology（PK/PD 属性，仅来自 dump.property）：
            id / struct_id / property_type / property_value / reference_type / reference_id
            property_type：half-life / protein_binding / vd / clearance /
                           bioavailability / Tmax / Cmax 等
            意义：这是整个知识图谱里唯一整理好的 PK 参数来源，其他库均无此数据。
            是金层 ADMET Agent 的直接数据源。

        xrefs（跨库ID映射，仅来自 dump.identifier）：
            id / struct_id / id_type / identifier
            id_type：ChEMBL_ID / PubChem_CID / DrugBank_ID / NDA / ...
            意义：DrugCentral 手工维护的上市药 ID 映射，精度高于 UniChem（覆盖更广但自动）。
            接驳：identifier(ChEMBL) → chembl.db compounds.chembl_id
                  identifier(PubChem) → unichem.db xrefs(src_id=22)

        【接驳汇总】
            unichem.db xrefs(src_id=34) ↔ drugs.struct_id（UniChem→DrugCentral 入口）
            drugs.inchikey → chembl.db compounds（结构层面，不依赖ID，最强关联）
            drug_target_interactions.uniprot_id → uniprot.db / string.db（靶点实体对齐）
            indications.umls_cui → sider.db indications.umls_cui（适应症双来源交叉）
            adverse_events.meddra_code → sider.db side_effects.meddra_cui（安全性双视角）
        价值：金层安全性 Agent 的核心数据源：已上市药物 MoA（gold standard）+
              真实世界不良事件信号 + 独家 PK 参数

    /sider/v4.1/   ✅ 已构建
        数据来源：http://sideeffects.embl.de/media/files/（SIDER 4.1，2015年定版，已停更）
        数据说明：覆盖 1430 个化合物、5868 个副作用术语，来源为 FDA/EMA 药物说明书。
        核心定位：DrugCentral FAERS 的"官方对照层"——FAERS 是"真实世界自发报告"（敏感但
                  有噪音），SIDER 是"厂商在说明书里承认的副作用"（保守但权威）。两者同时
                  有某个副作用 = 高置信度；只有 FAERS 有 = 新信号待验证；只有 SIDER 有
                  = 已知风险但发生率极低。这个双视角是安全性 Agent 的核心判断逻辑。
        主键说明：PubChem CID（flat，去立体异构），天然通过 UniChem src_id=22 桥接全库。

        【铜层下载文件】
        meddra_all_se.tsv.gz（核心，必下，约 14 万行）：
            所有副作用映射。列：CID_flat / CID_stereo / UMLS_CUI_药物 /
              MedDRA_concept_type / UMLS_CUI_MedDRA / side_effect_name
            concept_type 分两类：
              PT（Preferred Term）= MedDRA 标准术语，如"Nausea"
              LLT（Lower Level Term）= PT 的下位词/同义词，如"Feeling nauseous"
            两类都在文件里，银层只保留 PT（理由见下方银层设计）。
            铜层保留完整文件（含 LLT），日后若需要同义词查找可从铜层原文查。

        meddra_freq.tsv.gz（频率数据，必下，约 29 万行）：
            副作用发生频率区间。列：CID_flat / CID_stereo / UMLS_CUI_药物 /
              placebo（y/n）/ freq_lower / freq_upper / freq_description /
              meddra_type / UMLS_CUI_MedDRA / side_effect_name
            freq_lower/upper 为 0.0-1.0 的概率区间，来自说明书百分比（如"1-10%"→0.01/0.10）。
            部分条目只有文字描述（如"rare"），此时 lower/upper 为空。
            覆盖的药物-副作用对只有 meddra_all_se 的 ~30%——大多数说明书不报告频率。
            独家价值：是整个知识图谱里唯一量化"副作用发生概率"的数据，其他库均无此数据。

        meddra_all_indications.tsv.gz（适应症，必下，约 7 万行）：
            来自说明书的官方适应症。列：CID_flat / UMLS_CUI_药物 /
              detection_method / concept_name / meddra_concept_type / UMLS_CUI_MedDRA
            detection_method 分两类：
              NLP = 文本挖掘提取（可信度稍低）
              label annotated = 人工标注（高可信度）
            与 DrugCentral.indications（OMOP 标准化）、ChEMBL.drug_indications（临床阶段）
            三套适应症互相交叉验证：三者都有 = gold standard；只有一个来源 = 待复核。
            为何不与 meddra_all_se 合并：适应症和副作用虽然都是 MedDRA 术语，但语义截然
            相反（一个是"治这个病"，一个是"引起这个症状"），混在一张表查询会产生歧义。

        drug_names.tsv（药物名称映射，必下，约 1430 行，极小）：
            PubChem CID → 药物通用名。
            用途：银层 drugs 表的 name 字段来源；金层 Agent 展示结果时的人类可读名称。
            为何单独下载：meddra_all_se 等文件里只有 CID 数字，没有药物名称；
            且 UniChem/PubChem 里的名称字段不整洁（别名太多，不知哪个是通用名）。

        drug_atc_codes.tsv（ATC 分类，铜层冗余备用，约 1430 行，极小）：
            PubChem CID → ATC 编码（WHO 解剖学-治疗学-化学分类，5 级层级）。
            如：A10BK01 = 恩格列净（SGLT-2 抑制剂 → 血糖降低剂 → 内分泌代谢 → ...）。
            不单独建银层表，而是在 drugs 表里作为 atc_codes JSON 字段存储
            （一药可对应多个 ATC，JSON 比拆表更紧凑）。
            金层用途：同类药物聚类（如"找所有 β 受体阻滞剂"→ ATC C07 开头）。
            为何下载但不建主表：ATC 层级分析在 ChEMBL 里也有，SIDER 的 ATC 作为冗余
            交叉验证，不作为本库唯一来源。

        【不下载的文件及原因】
        SDF/结构文件：SIDER 没有提供结构文件，结构数据从 ChEMBL/PubChem 获取。
        MedDRA 层级文件（meddra.tsv）：ontology.db 已有 MeSH 层级；MedDRA 完整授权
            需付费，SIDER 提供的是免费子集且层级不完整，不如直接用 meddra_cui 查询
            DrugCentral adverse_events 表（同样是 MedDRA CUI，天然桥接）。

        【银层设计】
        drugs（药物实体表，来自 drug_names.tsv + drug_atc_codes.tsv）：
            cid（PK，PubChem CID flat）/ name / atc_codes（JSON）
            意义：cid 是 SIDER 全局主键，直接对应 UniChem src_id=22（PubChem）。
            atc_codes 用 JSON 数组（一药多 ATC 是常态，如甲氨蝶呤同时是抗风湿药和抗肿瘤药）。
            接驳：cid → unichem.db xrefs(src_id=22) → chembl_id / struct_id / ...

        side_effects（副作用事实表，来自 meddra_all_se，仅保留 PT 行）：
            id / cid / umls_cui_drug / meddra_cui / meddra_name
            为何只保留 PT，不保留 LLT：
              ① LLT 是 PT 的同义词或下位词，不代表独立临床概念，保留会让行数翻倍
              ② DrugCentral FAERS 用的也是 PT 级别，JOIN 对比必须术语层级一致
              ③ LLT 查询需求可从铜层原文获取，无需在银层冗余
            约 10 万行（去重后的药物×PT副作用对）。
            接驳：meddra_cui → drugcentral.db adverse_events.meddra_code
                  （同一副作用的"说明书视角"vs"真实世界信号"对比，安全性 Agent 核心逻辑）

        side_effect_freq（副作用频率表，来自 meddra_freq，仅保留 PT 行）：
            id / cid / meddra_cui / meddra_name / freq_lower / freq_upper /
            placebo_freq / meddra_type
            为何单独建表，不合并进 side_effects：
              ① 只有 ~30% 的药物×副作用对有频率数据；若合并则 side_effects 出现大量 NULL
              ② 分开后查询意图更清晰："有哪些副作用"和"副作用多常见"是两个不同的问题
              ③ 金层可按需 LEFT JOIN，不强制依赖频率数据
            freq_lower/upper NULL 表示说明书只有文字描述（如"rare/uncommon"），无数值区间。
            接驳：(cid, meddra_cui) → side_effects（扩展频率信息，同一主键连接）

        indications（适应症表，来自 meddra_all_indications，仅保留 PT 行）：
            id / cid / umls_cui_drug / concept_name / meddra_cui / detection_method
            detection_method 字段保留原值（NLP / label annotated），供金层过滤可信度用。
            为何适应症和副作用分两张表（而不是一张表加 type 字段）：
              适应症 JOIN 的下游是疾病数据库（ontology/OpenTargets）；
              副作用 JOIN 的下游是安全性数据（DrugCentral FAERS）；
              两者使用场景完全不同，合表只会增加查询复杂度。
            接驳：umls_cui_drug → drugcentral.db indications.umls_cui（适应症双来源交叉验证）
                  concept_name → ontology.db synonyms（疾病名标准化至 EFO/MONDO）

        【不建的表及原因】
        MedDRA 层级表：MedDRA SOC→HLGT→HLT→PT→LLT 层级是付费数据，SIDER 提供的
            meddra.tsv 层级不完整。用 meddra_cui 直接桥接 DrugCentral 更实用。
        LLT 同义词表：铜层原文保留了 LLT 行，有需要从铜层查，不在银层占空间。

        【接驳汇总】
            drugs.cid → unichem.db xrefs(src_id=22)（PubChem CID → 所有库 ID 入口）
            side_effects.meddra_cui → drugcentral.db adverse_events.meddra_code
                （SIDER 说明书承认 + DrugCentral FAERS 统计显著 → 安全性双视角）
            indications.umls_cui → drugcentral.db indications.umls_cui
            indications.concept_name → ontology.db synonyms（疾病名对齐 EFO/MONDO）
        价值：安全性 Agent 的"官方层"——说明书承认的副作用 + 量化频率（整个知识图谱唯一）

    /clinical_trials/202603/   🔲 待构建（优先级 P2，DepMap 完成后下一个）

        数据来源策略：不直接用 ClinicalTrials.gov 原始 XML（AllPublicXML.zip ~9GB，嵌套复杂）
        改用 AACT（Aggregate Analysis of ClinicalTrials.gov）：
            https://aact.ctti-clinicaltrials.org/
            AACT 由 Duke 大学维护，每日同步 ClinicalTrials.gov，已拆分为 ~50 张关系表，
            以 pipe-delimited 文本文件提供，无需解析 XML/JSON，是学术界标准用法。
            下载入口：https://aact.ctti-clinicaltrials.org/pipe_files
            单文件 ZIP：https://aact.ctti-clinicaltrials.org/static/static_db_copies/daily/pipe-delimited-export.zip
            ZIP 内每张表对应一个 .txt 文件（| 分隔，UTF-8，有表头行）

        【铜层下载文件】
        pipe-delimited-export.zip（整包下载，必下，~300-500MB 压缩）：
            内含全部 ~50 张表。整包下载一次，比逐个下载可靠且速度快。
            铜层解压后按需保留下列文件，其余可删除节省磁盘：

        studies.txt（必保留，~50-80MB 解压）：
            核心元数据。列含：nct_id / brief_title / official_title / overall_status /
              phase / study_type / enrollment / start_date / completion_date / brief_summary /
              last_update_posted_date / primary_completion_date
            overall_status 枚举：RECRUITING / COMPLETED / TERMINATED / WITHDRAWN /
              ACTIVE_NOT_RECRUITING / NOT_YET_RECRUITING / SUSPENDED
            phase 枚举：PHASE1 / PHASE1_PHASE2 / PHASE2 / PHASE2_PHASE3 / PHASE3 / PHASE4 / NA
            这是主键表，NCT_ID 贯穿所有其他表。

        interventions.txt（必保留，~20-30MB）：
            NCT_ID → 干预措施（药物/生物制剂/器械/手术/其他）。
            列：id / nct_id / intervention_type / name / description
            intervention_type=DRUG 或 BIOLOGICAL 的行是与药化数据库桥接的核心。
            name 字段（如 "imatinib mesylate" / "Gleevec"）是唯一可用的药物标识符，
            因为 ClinicalTrials 本身不存 InChIKey/CID，需要通过名称匹配 → UniChem。

        conditions.txt（必保留，~15-20MB）：
            NCT_ID → 研究适应症（自由文本，未标准化）。
            列：id / nct_id / name / downcase_name
            下游用 downcase_name → ontology.db synonyms 做模糊匹配标准化至 EFO/MONDO。

        browse_conditions.txt（必保留，~30-40MB）：
            NCT_ID → 条件对应的 MeSH 术语（由 NLM 自动标注）。
            列：id / nct_id / mesh_type / mesh_term / downcase_mesh_term
            MeSH 是标准化的，直接桥接 ontology.db terms(source=MESH)。
            这是 conditions.txt 的标准化版本，两者互补：
              conditions.txt：原始自由文本（信息更完整但噪声大）
              browse_conditions.txt：NLM MeSH 映射（标准化但可能缺失部分）

        browse_interventions.txt（必保留，~15-20MB）：
            NCT_ID → 干预措施的 MeSH 药物分类标注。
            列：id / nct_id / mesh_type / mesh_term / downcase_mesh_term
            与 browse_conditions 同结构，但描述药物而非疾病。
            MeSH 药物名称可通过 ontology.db 桥接到化学实体。

        designs.txt（铜层冗余备用，~25MB）：
            研究设计细节：随机化/盲法/干预模型/主要目的。
            列：nct_id / allocation / intervention_model / primary_purpose /
                observational_model / masking
            银层不建独立表，过滤 RCT（allocation=RANDOMIZED）时有用。

        calculated_values.txt（铜层冗余备用，~10MB）：
            由 AACT 预计算的汇总指标：实际入组人数、试验持续时间等。
            与 studies.txt 的 enrollment 字段互补（calculated 版更新、更准确）。

        eligibilities.txt（铜层冗余备用，~20MB）：
            入排标准（纯自由文本）。过大且结构化难，金层 RAG 检索时用原文。

        【不下载的文件及原因】
        facilities.txt / contacts.txt：研究地点和联系人，对 Agent 无价值。
        detailed_descriptions.txt：长文本研究描述，金层 RAG 时可回溯铜层原始 ZIP。
        baseline_measurements.txt / outcome_measurements.txt：详细结果数据，
            体积大且高度结构化复杂，目前场景不需要。
        documents.txt / provided_documents.txt：链接到外部 PDF，不在系统内存储。
        全量 AllPublicXML.zip：嵌套 XML 解析成本极高，AACT 已做了这件事，无需重复。

        【银层设计】
        studies（核心元数据，来自 studies.txt）：
            nct_id（PK）/ brief_title / overall_status / phase / study_type /
            enrollment / start_date / completion_date / last_updated
            约 50 万行（ClinicalTrials.gov 全量）。
            silver 过滤：只保留 study_type=INTERVENTIONAL（有干预组，排除观察性研究）。
            理由：OBSERVATIONAL 研究没有"测试药物"这一概念，与药化数据库无法桥接。
            接驳：nct_id → interventions / conditions / mesh_terms（一对多）

        interventions（干预措施，来自 interventions.txt）：
            id / nct_id / intervention_type / name / name_lower / description
            只保留 intervention_type IN ('DRUG', 'BIOLOGICAL')。
            理由：DEVICE/PROCEDURE/OTHER 无法与药化数据库桥接；DRUG+BIOLOGICAL 覆盖所有
            小分子药和抗体/疫苗，是金层最常用的查询入口（"这个药在哪些试验里被测试"）。

            【名称解析路径——以 PubChem 为枢纽】
            ClinicalTrials 药物名是自由文本，Gleevec / Imatinib / STI571 / CAS号 并存。
            正确路径：
              interventions.name_lower
                → pubchem.db synonyms.name_lower       ← PubChem 覆盖所有写法（1.15亿化合物）
                → pubchem.db compounds.cid
                → unichem.db xrefs(src_id=22)           ← CID → 全库 ID 桥接
                → chembl.db / drugcentral.db / sider.db
            为何必须经过 PubChem 而不直接匹配 ChEMBL/DrugCentral：
              同一药物有 10+ 种写法（通用名/商品名/研发代号/CAS号），
              ChEMBL compound_synonyms 只覆盖 ~260 万化合物，DrugCentral 只有 ~5000 个，
              PubChem synonyms 覆盖 1.15 亿化合物，是唯一能做到高召回的枢纽。
            注意：仍有部分尚未分配 CID 的新化合物无法解析，金层标记为 unresolved。

        conditions（适应症，来自 conditions.txt）：
            id / nct_id / name / downcase_name
            保留全量，不过滤（自由文本需保留原始，标准化由 mesh_terms 和金层处理）。
            接驳：downcase_name → ontology.db synonyms.synonym_lower（疾病名模糊匹配）

        mesh_terms（MeSH 标注，来自 browse_conditions + browse_interventions 合并）：
            id / nct_id / mesh_category（condition / intervention）/ mesh_term
            合并两个文件到一张表，用 mesh_category 区分。
            理由：两者结构相同，合并后只需一次 JOIN 即可查"某试验的所有 MeSH 标签"。
            mesh_term 直接桥接 ontology.db terms(source=MESH, term_name)，
            比 conditions.name 精准，是标准化路径的首选。
            接驳：mesh_term → ontology.db terms.term_name WHERE source='MESH'（精确桥接）

        【不建的表及原因】
        designs 表：designs.txt 的随机化/盲法字段可以通过在 studies 表加列解决，
            不需要独立表。银层构建时可加 is_randomized 布尔字段。
        eligibilities 表：纯自由文本，结构化价值低，留在铜层供 RAG 检索。
        outcomes 表：当前 Agent 场景不需要深度结果分析，留待未来扩展。

        【接驳汇总】
            interventions.name_lower → pubchem.db synonyms.name_lower（枢纽入口）
                → pubchem.db compounds.cid → unichem.db xrefs(src_id=22)
                → chembl.db / drugcentral.db / sider.db（全库统一桥接）
            mesh_terms(condition) → ontology.db terms.term_name WHERE source='MESH'
            conditions.downcase_name → ontology.db synonyms.synonym_lower（疾病名模糊桥接）
            studies.phase + [解析后的 chembl_id] → chembl.db drug_indications.max_phase
                （交叉验证：ChEMBL 静态阶段值 vs ClinicalTrials 实际注册试验）
        价值：金层临床开发 Agent 的核心数据源：化合物"走到哪个临床阶段"的直接证据。
              以 PubChem 为名称解析枢纽后，可高召回地把 ~43 万条试验里的药物名
              映射到 ChEMBL/DrugCentral ID，实现跨库联查。
              药物重定向场景：同一化合物在多个适应症注册试验 = 潜在重定向信号。

    ictrp 手动从who下载中国临床相关实验
        中国临床相关实验，构建了export，也写入了neo4j，但是铜层代码没有，只有银层

## 6. 基因组学与靶点验证 (Genomics & Validation)

    /gwas_catalog/202603/   ✅ 已构建
        gwas-catalog-associations_ontology-annotated.tsv：全量 GWAS 关联数据（核心）。
            含：rsID / 染色体坐标 / p值 / OR/Beta / 风险等位基因 / EFO本体注释
        gwas-catalog-studies_ontology-annotated.tsv：研究元数据（PMID/样本量/平台）。
        gwas-catalog-ancestry.tsv：样本祖先信息（铜层备用，人群分层分析）。
        银层：studies / associations（106万行，含p_value_mlog/-log10(p)）/ traits
        接驳：associations.rs_id → clinvar.db variants.rs_id（GWAS统计 vs 临床致病性双向验证）
              traits.efo_id → opentargets.db diseases.disease_id
        价值：补全ClinVar缺少的群体遗传统计视角（ClinVar=临床判断，GWAS=统计关联）

    /depmap/24q2/   🔄 构建中（优先级 P2）
        铜层已下载：Model.csv / CRISPRGeneEffect.csv / CRISPRGeneDependency.csv /
                   OmicsExpressionProteinCodingGenesTPMLogp1.csv / AchillesCommonEssentialControls.csv
        银层：cell_lines(1959) / gene_effect（过滤<-0.5）/ gene_dependency（>0.5）/ gene_expression（>1.0）
        注：场景偏肿瘤，通用药物发现优先级低于其他库；gene_effect 是验证靶点最硬的实验数据


## 7. 结构生物学：PDB   🔲 待构建（优先级 P1，SIDER 完成后下一个）

    数据来源：https://files.rcsb.org/pub/pdb/（RCSB PDB FTP）
              https://ftp.ebi.ac.uk/pub/databases/msd/sifts/（SIFTS，EBI维护）
    核心策略：不下载结构文件（.cif/.pdb），只建索引。210K+ 结构合计 >500GB，
              Agent 需要具体结构时再按需动态下载单个 .cif 文件。
              银层存的是"哪里有结构"和"结构里有什么"，不是结构本身。

    /pdb/202603/   🔄 构建中（优先级 P1，entries 表解析修复中）

        【铜层下载文件】
        entries.idx（必下，约20MB）：
            来源：https://files.rcsb.org/pub/pdb/derived_data/index/entries.idx
            所有 PDB 条目的基本元数据索引（无表头，固定宽度格式）。
            列：IDCODE / HEADER / ACCESSION_DATE / COMPOUND / SOURCE /
                AUTHOR / RESOLUTION / EXPERIMENT_TYPE
            约 21 万行，覆盖所有 X-ray / Cryo-EM / NMR / neutron 结构。
            是"PDB 里有没有这个蛋白的结构"查询的起点，全量 21 万行仅 20MB。
            为何不用 REST API：entries.idx 是批量下载，一次性拿到所有元数据；
            API 是单条查询，21 万次 API 调用不现实。

        pdb_entry_type.txt（必下，约1MB）：
            来源：https://files.rcsb.org/pub/pdb/derived_data/pdb_entry_type.txt
            格式：pdb_id / entry_type（prot / nuc / prot-nuc / carb）
            用于过滤 entries 表只保留蛋白相关条目。
            约 21 万行，极小。

        pdb_chain_uniprot.tsv.gz（必下，约15MB，SIFTS数据）：
            来源：https://ftp.ebi.ac.uk/pub/databases/msd/sifts/flatfiles/tsv/pdb_chain_uniprot.tsv.gz
            PDB chain → UniProt 的权威映射（SIFTS 项目，EBI 维护，每周更新）。
            列：PDB / CHAIN / SP_PRIMARY（UniProt accession）/ RES_BEG / RES_END /
                PDB_BEG / PDB_END / SP_BEG / SP_END（序列坐标对齐）
            约 70 万行（每条 PDB 条目可有多条链）。
            这是整个 PDB 银层最核心的文件：没有它，3D 结构数据完全无法与蛋白质
            功能数据（UniProt/STRING/BindingDB/DrugCentral）相连。
            SIFTS 数据经过序列比对（不只是靠名称），比 PDB 头文件里的 UniProt 注释
            更精确（PDB 头文件的 UniProt 字段经常缺失或过时）。

        components.cif.gz（必下，约180MB压缩）：
            来源：https://files.rcsb.org/pub/pdb/data/monomers/components.cif.gz
            PDB 化学成分字典（CCD，Chemical Component Dictionary）。
            每个 PDB 配体都有一个 3 字母代码（如 STI=伊马替尼，ATP=腺苷三磷酸）。
            每条记录包含：_chem_comp.id(3字母码) / name / formula / formula_weight /
                         type / _pdbx_chem_comp_descriptor(SMILES/InChI/InChIKey)
            约 4 万个化学成分，180MB 压缩（解压约 3GB，银层只提取关键字段）。
            这是"PDB 配体 3 字母码 → InChIKey → ChEMBL/DrugCentral"的唯一桥梁。
            银层解析时用流式扫描，不将整个 mmCIF 载入内存。

        cc-to-pdb.tss（铜层冗余备用，约30MB）：
            来源：http://ligand-expo.rcsb.org/dictionaries/cc-to-pdb.tss
            配体三字母码 → 含该配体的 PDB 条目列表。
            如：STI → [1IEP, 2HYY, 3CS9, ...]（所有含伊马替尼的结构）
            格式：每行 "CCD_code  PDB_ID1  PDB_ID2  ..."（空格分隔，不规则宽度）
            用于构建 entry_ligands 表（哪个 PDB 条目含哪些配体）。
            铜层备用：若此文件不可用，entry_ligands 表从 entries.idx 的 COMPOUND
            字段中解析（覆盖不完整）。

        【不下载的文件及原因】
        个别 .cif/.pdb 结构文件：合计 >500GB，按需动态下载才合理。
        pdb_seqres.txt.gz：蛋白序列数据 UniProt 已有，SIFTS 已做序列对齐，无需重复。
        HSSP / DSSP 文件：二级结构注释，当前 Agent 场景不需要。
        完整 SIFTS XML：单个 XML 每条目一个文件，TSV 汇总版本已足够。
        mmCIF 头文件（headers/）：entries.idx 已覆盖核心元数据，头文件冗余。

        【银层设计】
        entries（PDB 条目索引，来自 entries.idx + pdb_entry_type.txt）：
            pdb_id（PK）/ title / deposited_date / resolution / method /
            entry_type / organism_raw
            意义：21 万条结构的轻量索引，金层 Agent 回答"有没有/有多少蛋白X的晶体结构"。
            method：X-RAY DIFFRACTION / ELECTRON MICROSCOPY / SOLUTION NMR / 等。
            resolution 单位 Å，NULL 表示 NMR（无分辨率概念）。
            entry_type 过滤：prot / prot-nuc（含蛋白质），nuc（纯核酸，较少用）。
            接驳：pdb_id → chain_uniprot（一对多，一个结构多条链）

        chain_uniprot（PDB chain → UniProt 映射，来自 SIFTS pdb_chain_uniprot.tsv.gz）：
            id / pdb_id / chain_id / uniprot_id / res_beg / res_end / sp_beg / sp_end
            约 70 万行，是整个 PDB 银层最核心的表，没有它就无法桥接任何下游数据库。
            res_beg/end：PDB 结构中对应序列的起止残基（PDB 编号）
            sp_beg/end：UniProt 序列中对应片段的起止位置
            两对坐标用于判断该结构覆盖了蛋白质的哪个区域（如是否覆盖激酶结构域）。
            接驳：uniprot_id → uniprot.db proteins.accession（蛋白功能注释）
                  uniprot_id → string.db protein_aliases（PPI网络）
                  uniprot_id → drugcentral.db drug_target_interactions（靶点药物）
                  uniprot_id → bindingdb.db targets（结合亲和力）

        ligands（PDB 化学成分字典，来自 components.cif.gz）：
            ccd_id（PK，3字母码）/ name / formula / formula_weight /
            smiles / inchi / inchikey / component_type
            约 4 万条（含所有氨基酸/核苷酸/小分子配体/修饰残基）。
            component_type 过滤参考：NON-POLYMER（小分子配体）/ PEPTIDE-LIKE 等。
            银层保留全量（不过滤），让金层自己判断是否为"药物配体"。
            components.cif 是 mmCIF 格式，银层解析用状态机流式读取 _chem_comp 块。
            接驳：inchikey → unichem.db xrefs（→ ChEMBL / DrugCentral / PubChem）
                  inchikey → chembl.db compounds.standard_inchi_key（结构对齐）
                  这是把 PDB 配体与药化数据库打通的唯一通路。

        entry_ligands（PDB 条目 × 配体，来自 cc-to-pdb.tss）：
            id / pdb_id / ccd_id
            意义：反查"含伊马替尼(STI)的所有 PDB 结构"，或正查"1IEP 里有哪些配体"。
            对于金层"找该靶点所有共晶结构（含配体）"的查询是必要的。
            若 cc-to-pdb.tss 不可用，此表为空（退化为只查 entries + chain_uniprot）。
            接驳：pdb_id → entries / chain_uniprot（正查结构含哪些蛋白+配体组合）
                  ccd_id → ligands（获取配体化学信息）

        【不建的表及原因】
        sequences 表：UniProt 已有完整序列，SIFTS 已做对齐，PDB 序列不必再存。
        secondary_structure 表：当前 Agent 场景不需要 DSSP/STRIDE 注释。
        contacts 表：原子接触需要结构文件，是按需计算的工作，不适合预先索引。

        【接驳汇总】
            chain_uniprot.uniprot_id → uniprot.db proteins.accession（核心桥接）
            chain_uniprot.uniprot_id → drugcentral.db drug_target_interactions.uniprot_id
                （"靶点X有结构吗" + "哪些药物靶向X" → 药物-靶点-结构三角查询）
            ligands.inchikey → unichem.db xrefs（PDB配体→化合物ID→全库桥接）
            ligands.inchikey → chembl.db compounds（直接结构对齐）
            entry_ligands.ccd_id + chain_uniprot.uniprot_id
                → 共晶结构：某配体在某蛋白中的结合模式（结构生物学 Agent 核心查询）
        价值：回答"有没有这个靶点的已解析结构"，以及"哪些药物-靶点共晶存在于PDB"。
              金层结构生物学 Agent 的索引层：先查银层确认有无，再按需动态获取 .cif


## 8. 本体与标准术语 (Ontology & Vocabulary)   ✅ 已构建

    /ontology/202603/   — 三个本体统一一个 adapter，输出 ontology.db
        efo.obo：Experimental Factor Ontology（Open Targets 的疾病标准，~20MB）。
        efo.owl：EFO 完整 OWL 格式（铜层备用，含推理公理）。
        mondo.obo：MONDO 疾病本体（整合 OMIM/Orphanet/DOID，~50MB）。
        mondo.json：MONDO JSON-LD 格式（铜层备用，含完整注释）。
        desc2025.xml：MeSH 描述符全量 XML（含层级 TreeNumber，~280MB）。
        qual2025.xml：MeSH 限定符（铜层备用）。
        icd10cm_tabular_2025.xml：ICD-10-CM 全量（铜层备用，接驳临床数据）。
        银层：terms（EFO 90K + MONDO 40K + MeSH 31K，source字段区分）
              / hierarchy（父子层级 30万行，支持递归展开"所有糖尿病子类型"）
              / synonyms（疾病别名 52万行，Agent 名称解析入口）
              / xrefs（跨本体ID映射，OMIM/SNOMED/ICD10等）
        接驳：terms(EFO) → opentargets.db diseases.disease_id
              terms(MONDO) → clinvar.db variant_conditions.condition_id
              xrefs(MedGen) → clinvar.db variant_conditions.condition_id
              synonyms → 金层 Agent 疾病名称解析


## 9. PubChem   🔲 待构建（优先级 P2）

    数据来源：https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/
    全量规模：~1.15 亿化合物（CID），~3 亿物质（SID），~2.7 亿生物活性数据点
    核心策略：只下载 Extras/ 下的预编译扁平文件（CID→属性的映射），
              不下载全量化合物 SDF/JSON（TB 级别）。
              银层构建时过滤，只保留已出现在 unichem.db xrefs(src_id=22) 中的 CID，
              大幅压缩体积（1.15亿 → 约 1000-5000 万有生物活性的化合物）。

    /pubchem/202603/   🔲 待构建

        【PubChem 的独特价值——与现有库的差异分析】
        UniChem：有 PubChem CID 映射（src_id=22），但没有化合物名称和结构
        ChEMBL：有结构 + 同义词，但只覆盖 ~260 万生物活性化合物
        DrugCentral：只有 ~5000 个已上市药物
        SIDER：主键是 PubChem CID，需要通过 CID 查名称/结构
        PubChem 填补的空白：
          ① 名称解析（CAS号/IUPAC名/商品名 → CID）——覆盖所有 1.15 亿化合物
          ② CID → InChIKey——补全 SIDER 那 1430 个化合物的结构桥接
          ③ 药理学分类（MeSH pharmacological action）——DrugCentral/ChEMBL 没有这层分类
          ④ CAS 号查询——ChEMBL 有但不全，PubChem 最完整

        【铜层下载文件】
        CID-Synonym-filtered.gz（必下，约 800MB 压缩）：
            来源：https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/CID-Synonym-filtered.gz
            格式：每行 "CID\t名称"（tab 分隔，一个 CID 可有多行多个名称）
            约 1.5 亿行（过滤版，去掉纯数字/极长字符串等噪音，原始版 ~3 亿行）
            内容：通用名 / 商品名 / IUPAC 名 / CAS 号 / InChIKey / 别名 等
            独特价值：这是整个知识图谱里"名称 → 化合物 ID"最广的查找表
            ChEMBL 的 compound_synonyms 只有 ~260 万化合物；PubChem 覆盖全部 1.15 亿
            银层过滤：只保留 CID 在 unichem.db xrefs(src_id=22) 中的行，估计保留 ~3000 万行

        CID-InChI-Key.gz（必下，约 600MB 压缩）：
            来源：https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/CID-InChI-Key.gz
            格式：每行 "CID\tInChIKey"
            约 1.15 亿行（全量）
            独特价值：CID → InChIKey 是结构桥接的基础。
            UniChem 有 CID 但没有 InChIKey；ChEMBL 有 InChIKey 但不覆盖所有 CID。
            有了这张表，CID → InChIKey → chembl.db compounds.standard_inchi_key 就能直通。
            银层过滤：只保留 unichem.db 中的 CID（~1000-5000 万行）

        CID-MeSH（必下，约 3MB，极小）：
            来源：https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/CID-MeSH
            格式：每行 "CID\tMeSH Heading"（如 "2244\tAspirin"）
            约 3 万行（只有经过 MeSH 人工标注的化合物才有）
            内容：MeSH Pharmacological Actions（药理作用分类）+ MeSH Supplementary Concepts
            独特价值：DrugCentral/ChEMBL 无此分类；直接对应 ontology.db terms(source=MESH)
            全量保留（3 万行，无需过滤）

        CID-Title.gz（必下，约 200MB 压缩）：
            来源：https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/CID-Title.gz
            格式：每行 "CID\t首选名称"
            约 1.15 亿行，每个 CID 只有一行（即 preferred name / IUPAC name）
            区别于 CID-Synonym-filtered：这里每个 CID 只取一个最权威的名称
            银层 compounds 表的 preferred_name 字段来源
            银层过滤：同样只保留 unichem.db 中的 CID

        CID-SMILES.gz（铜层冗余备用，约 2GB 压缩）：
            来源：https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/CID-SMILES.gz
            格式：每行 "CID\t规范 SMILES"
            约 1.15 亿行
            冗余理由：ChEMBL 已有高质量 SMILES；PubChem SMILES 可作为第二来源校验
            体积大（2GB 压缩），银层构建时只保留 unichem.db 中的 CID
            若磁盘紧张可不下，缺少的结构可从 ChEMBL 补全

        【不下载的文件及原因】
        全量化合物 SDF/JSON（Compound/CURRENT-Full/）：TB 级，不可能全量下载
        生物活性数据（BioAssay/）：ChEMBL 已整理得更好，格式更标准
        物质数据（Substance/）：SID 是来源方提交的"毛数据"，CID 是经过去重的标准化版
        专利数据（Patent/）：当前场景不需要
        蛋白靶点数据（Target/）：ChEMBL/UniProt/BindingDB 已有更好覆盖

        【银层设计】
        compounds（CID → 核心属性，来自 CID-Title + CID-InChI-Key）：
            cid（PK）/ preferred_name / inchikey
            过滤：cid 在 unichem.db xrefs(src_id=22) 中（有生物活性意义的化合物）
            预估 ~1000-5000 万行
            意义：作为 CID 的"主记录"，其他表通过 cid 外键连接
            为何不加 SMILES/MW 等字段：
              SMILES 在 CID-SMILES.gz（铜层备用）；MW 可从 ChEMBL 查；
              这张表保持最小，快速查询 CID ↔ InChIKey ↔ 名称
            接驳：inchikey → chembl.db compounds.standard_inchi_key（结构对齐）
                  inchikey → unichem.db xrefs（→ 全库 ID 桥接，双向验证）
                  cid → sider.db drugs.cid（SIDER 的化合物名称来源）

        synonyms（名称 → CID 查找表，来自 CID-Synonym-filtered）：
            id / cid / name / name_lower / name_type
            name_type：CAS / InChIKey / Preferred / Trade / IUPAC / Other
            过滤：cid 在 unichem.db 中；name_type 通过正则推断（CAS 格式/InChIKey 格式）
            预估 ~3000 万行（每个化合物平均 5-10 个有效同义词）
            这是 PubChem 银层最核心的表，是整个知识图谱"名称解析"的终极后盾
            金层 Agent 收到"这是什么化合物"时的查询路径：
              synonyms.name_lower → cid → compounds.inchikey → unichem.db → 全库
            独家覆盖：CAS 号（科研论文常用，ChEMBL 有但不全）、IUPAC 名、商品名
            接驳：cid → compounds（主键连接）

        mesh_pharmacology（CID → MeSH 药理分类，来自 CID-MeSH）：
            id / cid / mesh_heading / mesh_heading_lower
            约 3 万行（全量保留，无需过滤）
            意义：回答"哪些化合物属于 beta 受体阻滞剂"或"这个化合物的药理分类是什么"
            MeSH Pharmacological Actions 是 FDA 使用的药理学分类标准，
            在 ChEMBL/DrugCentral 里没有对应的标准化字段
            接驳：mesh_heading → ontology.db terms.term_name WHERE source='MESH'
                  cid → compounds（主键）

        【不建的表及原因】
        smiles 表：铜层 CID-SMILES.gz 体积大，结构数据 ChEMBL 已有更高质量版本；
            需要时可从 ChEMBL 按 InChIKey JOIN 获取，不必在 PubChem 银层重复
        bioassay 表：ChEMBL 的 activities 表（~2000 万行）已覆盖大多数生物活性数据，
            且质量更高（经人工审核），PubChem BioAssay 原始数据噪音大
        patent 表：当前知识图谱场景不需要专利信息

        【接驳汇总】
            compounds.cid → unichem.db xrefs(src_id=22)（确认 CID 在我们系统中存在）
            compounds.inchikey → chembl.db compounds.standard_inchi_key（结构级打通）
            compounds.cid → sider.db drugs.cid（给 SIDER 的 1430 个化合物补全名称）
            synonyms.name_lower（全局名称解析，覆盖 CAS / IUPAC / 商品名）
            mesh_pharmacology.mesh_heading → ontology.db terms(source=MESH)
        价值：知识图谱的"名称解析层"——任何化合物名称（包括CAS号）→ CID → 全库打通；
              补全 SIDER CID 的名称/结构；药理分类查询的标准化入口。
              注意：PubChem 是"宽度"补充（覆盖所有化合物），
              ChEMBL 是"深度"来源（生物活性数据质量更高）。


## 10. 强化"外部链接引用" (Cross-References)

    UniChem：已归入第2节（化合物与药化深度），参见上方 ✅ 已构建条目。

    /ontology_xref/202603/   🔲 可选（优先级 P2）
        icd10_to_efo_mondo.tsv：ICD-10 → EFO/MONDO 对照表（临床数据标准化）。
        来源：OxO (Ontology Xref Service) 或 EMBL-EBI 手工整理版本。
        价值：ClinicalTrials 数据里用 ICD-10 编码的疾病，需要此表对齐到 EFO/MONDO。


## 11. ADC 抗体偶联药物 (Antibody-Drug Conjugates)

    定位：连接"抗体"与"小分子毒素"的桥梁模态，三元结构（抗体 + Linker + Payload）是核心。
    数据来源：ADCdb（idrblab.org/adcdb，NAR 2024），6,572 条 ADC，含临床/临床前/细胞数据。
    排除：ADC Review（adcreview.com）为新闻网站，无结构化数据库。
    已有库覆盖：Payload 化学结构 → PubChem/ChEMBL；靶点抗体序列 → Thera-SAbDab；
               临床管线 → ClinicalTrials；无需为 ADC 专门建 Payload 库。

    /adcdb/202603/   🔲 待构建

        【铜层下载文件】
        adc_data.csv（必下，~2-5MB）：
            来源：https://idrblab.org/adcdb/（需点击协议下载 SDF/CSV）
            字段：ADC 名称 / 抗体靶点 / Linker 类型（可裂解/不可裂解）/ Payload 名称 /
                  DAR（drug-antibody ratio）/ 临床阶段 / 适应症 / 批准状态 /
                  抗体格式（IgG1/IgG4/bispecific）/ ADMET 属性 / 体内/体外活性数据
        adc_structures.sdf（铜层冗余备用，可选）：
            Payload 和 Linker 的 SDF 化学结构，主要用于 SMILES 提取。
            若 CSV 中已含 SMILES 字段则无需单独下载。

        【银层设计】
        adcs（ADC 主表）：
            id / name / antibody_target / antibody_format / linker_type /
            linker_cleavable（bool）/ payload_name / dar / approval_status /
            clinical_phase / disease / moa_summary
            约 6,500 行，覆盖临床前到已上市的全阶段 ADC。
            clinical_phase 枚举：Approved / Phase3 / Phase2 / Phase1 / Preclinical / Cell-line only

        payloads（Payload 小分子表）：
            id / name / smiles / inchikey / pubchem_cid / chembl_id /
            payload_class（MMAE/DM1/DM4/SN-38/Dxd/PBD/Calicheamicin/Other）/ mechanism
            约 100-200 个独特 Payload（ADC 常用毒素种类有限）。
            payload_class 字段使 Agent 能回答"所有 MMAE ADC 有哪些"。

        linkers（Linker 化学表）：
            id / name / smiles / linker_type / chemistry_class /
            cleavage_trigger（protease/pH/glutathione/None）
            约 50-100 个独特 Linker 结构。

        adc_bioactivities（体内外活性，来自 ADCdb 活性数据）：
            id / adc_id / assay_type（cell_viability/xenograft/PDX）/
            cell_line / ic50_nm / in_vivo_model / efficacy_endpoint
            仅部分 ADC 有量化活性数据。

        【不建的表】
        antibody_sequences 表：Thera-SAbDab 已有治疗性抗体序列，通过 antibody_target 字段
            关联即可，不在 ADC 库里重复存储抗体序列。

        【接驳汇总】
            adcs.antibody_target → therasabdab.db antibodies.target（抗体-靶点对齐）
            payloads.inchikey → chembl.db compounds（Payload 生物活性数据）
            payloads.pubchem_cid → pubchem.db compounds（Payload 同义词/结构）
            payloads.inchikey → unichem.db xrefs（全库 ID 桥接）
            adcs.disease → ontology.db synonyms（适应症标准化至 EFO/MONDO）
        价值：ADC 药物发现 Agent 的专属数据层：三元结构组成（抗体-Linker-Payload）+
              DAR + 临床阶段，这些信息在 ChEMBL/DrugCentral 里没有系统收录。


## 12. PROTAC 与靶向蛋白降解剂 (Targeted Protein Degradation)

    定位：覆盖所有靶向蛋白降解模态，包括 PROTAC、分子胶、LYTAC 等 6 种类型。
    双库方案：PROTAC-DB 3.0（下载确认，PROTAC 专深）+ TPDdb（6 类降解剂，覆盖分子胶）。
    分工：PROTAC-DB 提供 PK 参数 + 三元复合物结构；TPDdb 补充分子胶（~6000条）及 LYTAC 等。

    /protacdb/202603/   🔲 待构建（优先级高，下载已确认）

        数据来源：http://cadd.zju.edu.cn/protacdb/（浙大 CADD 课题组，2025-02 v3.0）
        下载入口：http://cadd.zju.edu.cn/protacdb/downloads（SDF + CSV，点击许可协议即可）

        【铜层下载文件】
        protacs.csv（必下，~10MB）：
            6,111 条 PROTAC，字段：名称 / SMILES / InChIKey / 靶蛋白（POI）/ E3 连接酶 /
            Warhead 名称 / Linker 名称 / MW / cLogP / TPSA / 临床阶段
        protac_bioactivities.csv（必下，~15MB）：
            体内外活性：DC50（半数降解浓度）/ Dmax（最大降解率）/ IC50 / 细胞系 / 物种
        warheads.csv（必下，~2MB）：
            569 个 Warhead，含 SMILES / 靶点残基 / 共价/非共价类型
        linkers.csv（必下，~3MB）：
            2,753 个 Linker，含 SMILES / 长度 / 化学类型（PEG/alkyl/heterocyclic）
        e3_ligands.csv（必下，~1MB）：
            107 个 E3 连接酶配体，含 SMILES / E3 连接酶名称（CRBN/VHL/MDM2/cIAP1 等）
        ternary_complexes.csv（铜层冗余备用）：
            959 个三元复合物 PDB 结构（PROTAC + POI + E3），关键结构数据。

        【银层设计】
        protacs（PROTAC 主表）：
            id / name / smiles / inchikey / poi_gene / poi_uniprot /
            e3_ligase / e3_uniprot / warhead_id / linker_id / e3_ligand_id /
            mw / clogp / tpsa / clinical_phase
            连接 warheads / linkers / e3_ligands 三个组件表，可重构 PROTAC 三元结构。

        warheads（Warhead 弹头表）：
            id / name / smiles / inchikey / target_residue（Cys/Lys/etc）/
            covalent_type（irreversible/reversible/non-covalent）/ mechanism
            连接共价模态：warhead 弹头与 CovalentInDB 数据交叉验证。

        linkers（Linker 接头表）：
            id / name / smiles / chain_length / chemistry_class /
            solubility_tag（PEG/Yes/No）

        e3_ligands（E3 配体表）：
            id / name / smiles / inchikey / e3_ligase / e3_uniprot /
            e3_class（CRBN/VHL/MDM2/cIAP1/KEAP1/RNF4/Others）

        bioactivities（降解活性表）：
            id / protac_id / cell_line / species / dc50_nm / dmax_pct /
            ic50_nm / dc50_condition / assay_type
            DC50 和 Dmax 是 PROTAC 特有的活性描述符，ChEMBL 没有系统收录。

        ternary_structures（三元复合物结构）：
            id / protac_id / pdb_id / poi_chain / e3_chain / resolution_a
            约 959 行，与 pdb.db entries 桥接。

        【接驳汇总】
            protacs.poi_uniprot → uniprot.db proteins（靶蛋白注释）
            protacs.e3_uniprot → uniprot.db proteins（E3 连接酶注释）
            protacs.inchikey → chembl.db / pubchem.db（化学结构桥接）
            warheads → covalentindb.db covalent_compounds（共价弹头交叉验证）
            ternary_structures.pdb_id → pdb.db entries（三元复合物结构索引）

    /tpddb/202603/   🔲 待构建（下载需探活）

        数据来源：https://idrblab.org/TPDdb/（idrblab 课题组，NAR 2026）
        规模：~28,655 条降解剂，6 种类型，包含 PROTAC-DB 没有的分子胶（6,002 条）和 LYTAC（249 条）。

        【铜层下载文件】
        tpddb_data.csv/xlsx（必下，~20-30MB）：
            字段：degrader_type / 名称 / SMILES / InChIKey / POI 靶点 / E3 连接酶 /
                  DC50_nM / Dmax_% / IC50_nM / 细胞系 / 疾病 / PubMed ID
        注：下载页面需测试（idrblab.org 此前 ADCdb 需点击协议），若不可下载则考虑
            通过 API 逐页抓取（TPDdb 有 REST API 接口）。

        【银层设计】
        tpd_degraders（统一降解剂表，覆盖 6 种类型）：
            id / source（TPDdb/PROTAC-DB）/ degrader_type /
            name / smiles / inchikey / poi_gene / poi_uniprot /
            e3_ligase / linker_type / mw / clinical_phase
            degrader_type 枚举：PROTAC / MolecularGlue / LYTAC / ATTEC / AUTAC / AUTOTAC
            重要：分子胶（Molecular Glue）无 Linker，通过诱导 E3 与靶蛋白直接接触实现降解，
            不能用 PROTAC 三元结构模型描述，需单独标注。

        tpd_bioactivities（活性表）：
            id / degrader_id / cell_line / dc50_nm / dmax_pct / ic50_nm

        【接驳汇总】
            tpd_degraders（PROTAC 类型）→ protacdb.db protacs（SMILES/InChIKey 去重合并）
            tpd_degraders.poi_uniprot → uniprot.db proteins
            tpd_degraders.inchikey → chembl.db / pubchem.db
        价值：PROTAC-DB 是 PROTAC 专深库（PK+结构），TPDdb 是降解剂宽度库（含分子胶+LYTAC）；
              两库合用才能覆盖完整的靶向蛋白降解药物空间。


## 13. 共价小分子 (Covalent Inhibitors)

    定位：含共价弹头的小分子抑制剂，涵盖不可逆（如奥西替尼、伊布替尼）和可逆共价两类。
    双库方案：CovalentInDB 2.0（化学 + 机制）+ CovBinderInPDB（PDB 结构证据）。
    与 PROTAC 的关联：PROTAC warheads 共享共价弹头化学，两库通过弹头 SMILES 可交叉验证。

    /covalentindb/202603/   🔲 待构建

        数据来源：https://covalentindb.idruglab.cn/（中山大学 iDrugLab，v2.0）
        规模：~4,300 条共价小分子，含临床在研和批准药物。

        【铜层下载文件】
        covalentindb.csv（必下，~3-5MB）：
            字段：化合物名称 / SMILES / InChIKey / 靶标基因 / 靶标 UniProt /
                  弹头类型（Michael acceptor/electrophilic carbonyl/etc）/
                  反应机制（irreversible/reversible-covalent/two-step）/
                  IC50_nM / 疾病适应症 / PubMed ID / 临床阶段
        covalentindb_warheads.csv（铜层冗余备用）：
            弹头化学分类和典型靶点残基类型。

        【银层设计】
        covalent_compounds（共价化合物主表）：
            id / name / smiles / inchikey / target_gene / target_uniprot /
            warhead_type / warhead_smarts（弹头子结构 SMARTS 模式）/
            mechanism（irreversible/reversible_covalent/two-step）/
            ic50_nm / clinical_phase / disease
            mechanism 三类说明：
              irreversible = 永久共价键（如阿司匹林乙酰化COX）
              reversible_covalent = 形成共价键但可水解（如硼酸类蛋白酶体抑制剂）
              two-step = 先非共价结合再共价（如 EGFR 抑制剂奥西替尼）

        warhead_classes（弹头分类参考表）：
            id / warhead_name / chemistry / typical_residue（Cys/Lys/Ser/Tyr/His/etc）/
            reversibility / example_drug
            约 20-30 类弹头化学类型，是化学基因组学分析的索引。

        【接驳汇总】
            covalent_compounds.inchikey → chembl.db compounds（活性数据）
            covalent_compounds.target_uniprot → uniprot.db proteins
            covalent_compounds.inchikey → pubchem.db compounds
            warhead_type → protacdb.db warheads（PROTAC 弹头交叉验证）
        价值：共价抑制剂的化学 + 机制层；与 CovBinderInPDB 的结构证据互补。

    /covbinderinpdb/202603/   🔲 待构建（下载需探活）

        数据来源：http://yzhang.hpc.nyu.edu/CovBinderInPDB/（NYU，J. Chem. Inf. Model. 2022）
        规模：7,375 个共价修饰记录，2,189 个独特共价小分子，3,555 个 PDB 共晶结构。
        注：官网下载页返回 404，bronze.py 需先测试可用性，不可用则从 CovBinderInPDB API 抓取。

        【铜层下载文件】
        covbinder_data.csv（必下，~5MB）：
            字段：PDB ID / 链 ID / 靶蛋白 UniProt / 被修饰残基类型（Cys/Lys/Ser/Tyr/等）/
                  残基编号 / 小分子 CCD 码 / 小分子 SMILES / 反应基团分类 / 分辨率
        注：9 类靶点残基（Cys 最多，其次 Lys/Ser，Asp/Glu/His/Met/Thr/Tyr 较少）。

        【银层设计】
        cov_structures（共价结合 PDB 结构索引）：
            id / pdb_id / resolution_a / chain_id / target_uniprot / target_gene
            约 3,555 行。

        cov_modifications（共价修饰事件）：
            id / pdb_id / chain_id / residue_type / residue_number /
            warhead_class / modification_type（addition/substitution）
            覆盖 9 类靶点残基，是统计"Cys 共价药物最多"这类问题的基础。

        cov_binders（共价小分子化学表）：
            id / ccd_code / name / smiles / inchikey / reactive_group / mechanism
            约 2,189 个独特小分子。

        【接驳汇总】
            cov_structures.pdb_id → pdb.db entries（PDB 结构质量信息）
            cov_structures.target_uniprot → uniprot.db proteins
            cov_binders.inchikey → covalentindb.db covalent_compounds（同一化合物，两种视角）
            cov_binders.ccd_code → pdb.db ligands（PDB 配体化学信息）
        价值：共价结合的结构证据层——"哪些蛋白有共价结合的 PDB 结构"，
              与 CovalentInDB（化学+机制）形成"化学 + 结构"双视角。


## 14. 肽类药物 (Therapeutic Peptides & Antimicrobial Peptides)

    定位：覆盖治疗性肽和抗菌肽两个子方向，重点在序列 + 活性 + 修饰 + 来源生物。
    三库分工：DRAMP（功能肽大库）+ CAMP（抗菌肽，含 MIC + 溶血数据）+ APD3（精细标注 + 机制）。
    排除：PepBank（停更2007，网站故障）/ BIOPEP-UWM（食品肽为主，无批量下载）。

    /dramp/202603/   🔲 待构建

        数据来源：https://dramp.cpu-bioinformatics.com/（中国药科大学，v3.0，2023更新）
        规模：26,000+ 条，包含抗菌肽（AMP）/ 抗病毒肽 / 抗肿瘤肽 / 多功能肽。

        【铜层下载文件】
        DRAMP_generalDataset.xlsx（必下，~15MB）：
            完整数据集。字段：DRAMP ID / 名称 / 序列 / 活性类型 / MIC / 来源生物 /
            化学修饰 / 靶标生物 / 结构类型 / PDB ID / PubMed ID
        DRAMP_specialDataset.xlsx（铜层冗余备用）：
            特殊亚类（天然/合成/食品来源肽等的分类子集）。

        【银层设计】
        peptides（肽主表）：
            id / dramp_id / name / sequence / length / source_organism /
            is_modified（bool）/ modifications（JSON，如 "C端酰胺化/二硫键" 等）/
            has_structure（bool）/ pdb_id
            约 26,000 行。

        peptide_activities（活性表）：
            id / peptide_id / activity_type（antimicrobial/antiviral/antifungal/
            antitumor/antioxidant/immunomodulatory/other）/
            target_organism / mic_ugml / mic_nm / ic50_nm
            一条肽可有多种活性（多行）。

        【接驳汇总】
            peptides.pdb_id → pdb.db entries（肽段 3D 结构）
            peptide_activities.target_organism → 未来 NCBI Taxonomy 接驳

    /camp/202603/   🔲 待构建

        数据来源：http://camp.bicnirrh.res.in/（NIRRH，CAMPR4，NAR 2023）
        规模：24,243 条 AMP 序列，含天然 + 合成，有 MIC 和溶血浓度数据。

        【铜层下载文件】
        camp_sequences.fasta（必下，~5MB）：24,243 条 AMP 序列。
        camp_metadata.csv（必下，~8MB）：
            字段：CAMP ID / 名称 / 来源 / 靶标生物 / MIC_ugml / 溶血浓度 /
            N/C 末端修饰 / 非标准氨基酸 / 是否合成 / 家族 ID / PubMed ID

        【银层设计】
        amp_sequences（AMP 序列表）：
            id / camp_id / name / sequence / length / source_organism / is_synthetic /
            has_unusual_aa（bool）/ family_id
        amp_activities（AMP 活性表）：
            id / camp_id / target_organism / mic_ugml / hemolytic_conc_ugml /
            activity_class（active/inactive/inconclusive）
            CAMP 特色：hemolytic_conc 字段量化溶血毒性，是治疗窗口估算的关键数据。
        amp_families（AMP 家族注释）：
            id / family_name / conserved_features / hmm_id
            约 263 个 AMP 家族。

        【接驳汇总】
            amp_sequences.camp_id → dramp.db peptides（序列去重、同一肽双视角）
            amp_activities.target_organism → 未来 NCBI Taxonomy

    /apd3/202603/   🔲 待构建

        数据来源：https://aps.unmc.edu（内布拉斯加大学，APD3，2023 更新）
        规模：~3,401 条天然 AMP，精细标注耐盐性 / 溶血性 / 作用机制。
        特色：APD3 是 AMP 领域历史最长的数据库（20+ 年），人工审核质量最高。

        【铜层下载文件】
        apd3_sequences.fasta（必下，~1MB）：3,401 条天然 AMP 序列。
        apd3_metadata.csv（必下，~2MB）：
            字段：APD ID / 名称 / 序列 / 来源物种 / 来源分类（动物/植物/细菌/真菌/合成）/
            抗菌活性 / 抗真菌 / 抗病毒 / 抗肿瘤 / 耐盐性（salt-sensitive/insensitive）/
            溶血性（是/否）/ 靶标类型（G+/G-/真菌/病毒/肿瘤）/ 作用机制（membrane disruption/etc）/
            特殊结构（二硫键/环肽/脂肽）

        【银层设计】
        apd3_peptides（APD3 精标注肽表）：
            id / apd_id / name / sequence / length / source_class（Animal/Plant/Bacteria/Synthetic）/
            mechanism / is_hemolytic / salt_sensitive / target_types（JSON）/
            has_disulfide / is_cyclic / is_lipopeptide
            mechanism 字段独有（如 "membrane disruption / pore formation / intracellular target"），
            是 APD3 相比 DRAMP/CAMP 的核心差异。

        apd3_activities（活性标注）：
            id / apd_id / activity_category / target_class / active（bool）

        【三库关系与去重策略】
        三库序列重叠率约 30-40%（同一天然 AMP 在多个库都有收录）。
        不做去重合并，而是各自保留并通过序列相似度关联：
          peptide_crossref 表（gold 层构建）：
            dramp_id / camp_id / apd_id / sequence_identity（100%精确 / 99% / etc）
        理由：三库对同一肽的活性标注可能不同（不同实验条件），保留各库原始数据更可靠；
              去重合并反而会丢失差异信息。

        【整体接驳汇总】
            dramp.db peptides.pdb_id → pdb.db entries（肽段结构）
            camp.db + apd3.db 序列 → therasabdab.db sequences（治疗性肽与抗体序列区分）
            all peptide sequences → 未来 embedding 计算（序列相似度网络）
        价值：肽类 Agent 查询三层数据：
              DRAMP（宽度，26K，含多功能肽）→ CAMP（抗菌深度，含溶血数据）→ APD3（机制精标注）


---

# 🛡️ 基石层的"三项管理制度"

## 不可变原则 (Immutability)：
    /data/raw/ 下的文件一旦下载，严禁修改。任何格式转换（如 JSON 转 CSV）都属于白银层（Silver Layer）的工作。

## Schema 日志制度：
    每个文件夹内必须包含一个 meta.json。
    记录：original_release_version，download_url, version, record_count, md5_hash。
    data_summary.json。内容：关键列的空值率（Null Rate）。唯一键（Primary Key）的重复检查。
    核心统计量（例如：BindingDB 中 IC50 的取值范围是否正常）。
    原因：原始数据下载过程中可能因为网络抖动导致文件不完整（虽然 MD5 能校验文件，但校验不了 API 侧的数据截断）。

## 标准化命名 (Naming Convention)：
    所有文件名小写，用下划线连接。
    日期统一采用 YYYYMMDD 格式。


# 🛠️ 整理时的"金律" (Engineering Best Practices)

    银层优先 SQLite：所有数据解析后存为 SQLite，WAL 模式，适合 Agent 并发查询。
    大表分批写入：超过百万行的表用 executemany + 批次（10k-50k行），避免内存溢出。
    流式解析大文件：gzip 大文件用 zcat 子进程替代 Python gzip.open，速度快 5-10 倍。
    幂等设计：所有 silver.run() 先检查表是否已有数据，有则跳过（--force-silver 强制重建）。
    Schema 日志：在每个库的文件夹里放一个 meta.json，记录版本、MD5、下载时间。
    计算 Hash：下载完原始文件后，算一个 MD5 存起来。防止文件损坏时难以定位。


# 建议
建议：为每个蛋白和药物生成一个标准的描述性文本块 (Snippet)，并预先计算向量。
原因：LLM 在处理纯 SQL 数据时缺乏"语感"，预设的文本描述能极大提高 RAG 的检索精度。
