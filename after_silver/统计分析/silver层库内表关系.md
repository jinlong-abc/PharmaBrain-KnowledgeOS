# 银层库内表关系索引

> 记录每个 `.db` 内部各表之间通过哪些列相互关联。
> 格式：`子表.外键列` → `主表.主键列`

---

## uniprot.db

**核心主表**：`proteins`（accession 为主键）

```
proteins.accession
    ← annotations.accession       每条功能注释归属哪条蛋白
    ← xrefs.accession             每条外部 ID 归属哪条蛋白
    ← features.accession          每个功能区域归属哪条蛋白
```

---

## go.db

**核心主表**：`terms`（go_id 为主键）

```
terms.go_id
    ← term_relations.child_id     该术语是哪些关系的子节点
    ← term_relations.parent_id    该术语是哪些关系的父节点
    ← protein_annotations.go_id  哪些蛋白被注释到该术语
```

---

## kegg.db

**两条主线**：通路和基因各自独立，通过 `pathway_genes` 交汇

```
pathways.kegg_id
    ← pathway_genes.pathway_id   通路包含哪些基因（多对多中间表）

genes.kegg_gene_id
    ← pathway_genes.gene_id      基因属于哪些通路（多对多中间表）
    ← gene_xrefs.kegg_gene_id    基因在外部库（UniProt/Ensembl/NCBI）的 ID
```

> `compounds` 和 `drugs` 当前独立，无内部外键关联。

---

## chembl.db

**两条主线**：化合物和靶点通过 `activities` 交汇

```
compounds.chembl_id
    ← activities.molecule_chembl_id       化合物参与的活性测量
    ← drug_indications.molecule_chembl_id 化合物的临床适应症
    ← nct_to_chembl.molecule_chembl_id    化合物关联的临床试验

targets.chembl_id
    ← activities.target_chembl_id         靶点参与的活性测量
    ← target_uniprot.target_chembl_id     靶点对应的 UniProt 组分

drug_indications.drugind_id
    ← nct_to_chembl.drugind_id            适应症对应的临床试验记录
```

---

## opentargets.db

**两条主线**：靶点和疾病通过 `associations` / `evidence` 交汇

```
targets.ensembl_id
    ← associations.target_id      靶点↔疾病综合评分
    ← evidence.target_id          靶点↔疾病单条证据
    ← drug_mechanisms.target_id   靶点↔药物作用机制

diseases.disease_id
    ← associations.disease_id     靶点↔疾病综合评分
    ← evidence.disease_id         靶点↔疾病单条证据
```

---

## reactome.db

**核心主表**：`pathways`（pathway_id 为主键）

```
pathways.pathway_id
    ← pathway_relations.parent_id  该通路作为父通路的关系
    ← pathway_relations.child_id   该通路作为子通路的关系
    ← protein_pathways.pathway_id  哪些蛋白参与该通路
    ← gene_pathways.pathway_id     哪些基因参与该通路
    ← pathway_go_terms.pathway_id  该通路关联的 GO 术语
```

---

## clinvar.db

**核心主表**：`variants`（variation_id 为主键）

```
variants.variation_id
    ← variant_conditions.variation_id  变异关联的疾病/表型及临床意义
    ← variant_citations.variation_id   变异引用的文献（PubMed ID）
```

---

## bindingdb.db

**核心主表**：`ligands` 和 `targets`，通过 `measurements` 交汇

```
ligands.inchi_key
    ← measurements.ligand_inchi_key   该配体的所有结合实验记录

targets.uniprot_id
    ← measurements.target_uniprot     该靶点的所有结合实验记录
```

---

## string.db

**核心主表**：`proteins`（string_id 为主键）

```
proteins.string_id
    ← protein_aliases.string_id  蛋白的基因名/UniProt 等别名
    ← interactions.protein_a     作为互作对中的蛋白 A
    ← interactions.protein_b     作为互作对中的蛋白 B
```

---

## unichem.db

**核心主表**：`sources`（src_id 为主键）

```
sources.src_id
    ← xrefs.src_id   该数据源下的所有化合物 ID 映射记录
```

> 同一化合物的不同库 ID 通过 `xrefs.uci`（UniChem 内部 ID）横向关联。

---

## ontology.db

**核心主表**：`terms`（term_id 为主键）

```
terms.term_id
    ← hierarchy.child_id    该术语是哪些层级关系的子节点
    ← hierarchy.parent_id   该术语是哪些层级关系的父节点
    ← synonyms.term_id      该术语的所有同义词
    ← xrefs.term_id         该术语对应的外部 ID（OMIM/MeSH…）
```

---

## gwas.db

**两条主线**：研究和性状通过 `associations` 交汇

```
studies.pubmed_id
    ← associations.pubmed_id    该研究报告的所有 SNP↔性状关联

traits.efo_id
    ← associations.efo_id       该性状的所有关联记录
```

---

## drugcentral.db

**核心主表**：`drugs`（struct_id 为主键）

```
drugs.struct_id
    ← drug_target_interactions.struct_id  该药物的靶点结合数据
    ← indications.struct_id               该药物的适应症
    ← adverse_events.struct_id            该药物的 FAERS 不良事件信号
    ← pharmacology.struct_id              该药物的 PK/PD 属性
    ← xrefs.struct_id                     该药物的外部库 ID（ChEMBL/DrugBank…）
```

---

## sider.db

**核心主表**：`drugs`（cid/PubChem 为主键）

```
drugs.cid
    ← side_effects.cid        该药物说明书记载的副作用（是/否）
    ← side_effect_freq.cid    该药物副作用的量化频率（%）
    ← indications.cid         该药物说明书记载的适应症
```

---

## pdb.db

**两条主线**：结构条目和配体通过 `entry_ligands` 交汇

```
entries.pdb_id
    ← chain_uniprot.pdb_id    该结构各链对应的 UniProt 区段（SIFTS）
    ← entry_ligands.pdb_id    该结构含有的配体

ligands.ccd_id
    ← entry_ligands.ccd_id    该配体出现在哪些 PDB 结构中
```

---

## depmap.db

**核心主表**：`cell_lines`（model_id 为主键）

```
cell_lines.model_id
    ← gene_effect.model_id      该细胞系的 CRISPR 基因效应评分
    ← gene_dependency.model_id  该细胞系的基因依赖概率
    ← gene_expression.model_id  该细胞系的基因表达量（TPM）
```

---

## clinicaltrials.db

**核心主表**：`studies`（nct_id 为主键）

```
studies.nct_id
    ← interventions.nct_id  该试验使用的药物/干预手段
    ← conditions.nct_id     该试验针对的适应症/疾病
    ← mesh_terms.nct_id     该试验的 MeSH 分类标签
```

---

## pubchem.db

**核心主表**：`compounds`（cid 为主键）

```
compounds.cid
    ← synonyms.cid            该化合物的所有名称/同义词
    ← mesh_pharmacology.cid   该化合物的 MeSH 药理分类
```

---

## therasabdab.db

**核心主表**：`antibodies`（id 为主键）

```
antibodies.id
    ← sequences.antibody_id   该抗体的重/轻链序列及 CDR 分区
    ← targets.antibody_id     该抗体的靶点（UniProt/基因名）
    ← structures.antibody_id  该抗体的 PDB 晶体结构记录
```

---

## sabdab.db

**两级关联**：结构 → 链对 → 抗原/亲和力

```
structures.pdb_id
    ← chain_pairs.pdb_id      该结构的重/轻链配对信息

chain_pairs.id
    ← antigens.chain_pair_id  该链对对应的抗原信息
    ← affinities.chain_pair_id 该链对测量的结合亲和力
```

---

## imgt.db

> 仅 `germline_genes` 一张表，无内部关联。

---

## protacdb.db

**三类化合物各自独立，内部活性数据通过 ID 关联**

```
protacs.protac_id
    ← protac_bioactivities.protac_id   PROTAC 的降解/结合活性数据

warheads.warhead_id
    ← warhead_bioactivities.warhead_id  弹头的靶点结合活性数据

e3_ligands.e3_id
    ← e3_ligand_bioactivities.e3_id     E3 配体的结合活性数据
```

> `linkers` 表当前独立，无活性子表。

---

## tpddb.db

**核心主表**：`tpd_compounds`（tpd_id 为主键）

```
tpd_compounds.tpd_id
    ← tpd_bioactivities.tpd_id    该降解剂的活性测量（DC50/Dmax/IC50）
    ← tpd_diseases.tpd_id         该降解剂关联的疾病/适应症
    ← tpd_pdb_structures.tpd_id   该降解剂的三元复合物 PDB 结构
```

---

## covbinderinpdb.db

**两条主线**：PDB 结构和共价配体通过 `cov_modifications` 交汇

```
cov_structures.pdb_id
    ← cov_modifications.pdb_id    该结构中发生的所有共价修饰事件

cov_binders.ccd_code
    ← cov_modifications.ccd_code  该共价配体参与的所有修饰事件
```

> `cov_modifications` 是中间表，同时关联结构（pdb_id）和配体（ccd_code）。

---

## camp.db

**核心主表**：`amp_sequences`（camp_id 为主键）

```
amp_sequences.camp_id
    ← amp_activities.camp_id   该 AMP 序列的活性注释（抗菌/溶血等）
```

---

## dramp.db

**核心主表**：`dramp_sequences`（dramp_id 为主键）

```
dramp_sequences.dramp_id
    ← dramp_patents.dramp_id    该序列的专利记录
    ← dramp_stability.dramp_id  该序列的半衰期/稳定性数据
```

---

## adcdb.db

**核心主表**：`adcs`（adc_id 为主键），通过四个外键引用四类组件

```
adcs.adc_id
    ← adc_indications.adc_id     该 ADC 的适应症及临床状态
    ← adc_bioactivities.adc_id   该 ADC 的体内/体外活性数据

adcs.antibody_id    → antibodies.antibody_id   ADC 使用的抗体（序列/亚型）
adcs.antigen_id     → antigens.antigen_id       ADC 靶向的抗原（UniProt/序列）
adcs.payload_id     → payloads.payload_id       ADC 携带的载药（机制/结构）
adcs.linker_id      → linkers.linker_id         ADC 使用的连接子（可切割性）
adcs.payload_target_id → payload_targets.target_id  载药的分子靶点
```

---

## 汇总：关联模式分类

| 模式 | 代表数据库 | 说明 |
|------|-----------|------|
| **星型**（一主多从） | uniprot / clinvar / drugcentral / depmap / clinicaltrials / sider / tpddb / dramp / camp | 一张主表，多张子表通过主键向主表挂载 |
| **多对多中间表** | kegg / chembl / bindingdb / covbinderinpdb | 两张主表通过中间表（pathway_genes / activities / measurements / cov_modifications）交汇 |
| **层级树** | go / ontology / reactome | 同一张表自引用，或单独的关系表记录父子节点 |
| **两级级联** | sabdab / therasabdab | 主表 → 中间实体 → 末端属性表，两跳才能取全数据 |
| **组件引用** | adcdb / protacdb | 主实体通过多个外键分别引用各个子组件表 |
