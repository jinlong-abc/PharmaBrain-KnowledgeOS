# 银层数据整理工作区

> **目标**：逐库清洗筛选银层数据，为终极知识图谱、金层 LLM/Agent 外接记忆知识库构建做准备。
> **原则**：金层将来可能用到的数据，必须先在银层建好，再让金层读银层。

---

## 整理进度总览

| 数据库 | 分组 | 表结构核查 | 质量检查 | 清洗规则 | 接驳验证 | KG方案 | 完成 |
|--------|------|-----------|----------|----------|----------|--------|------|
| [UniProt](uniprot/研究笔记.md) | 蛋白质核心 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [GO](go/研究笔记.md) | 蛋白质核心 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [STRING](string/研究笔记.md) | 蛋白质核心 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [KEGG](kegg/研究笔记.md) | 通路机制 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [Reactome](reactome/研究笔记.md) | 通路机制 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [ChEMBL](chembl/研究笔记.md) | 小分子药化 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [BindingDB](bindingdb/研究笔记.md) | 小分子药化 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [UniChem](unichem/研究笔记.md) | 小分子药化 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [PubChem](pubchem/研究笔记.md) | 小分子药化 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [DrugCentral](drugcentral/研究笔记.md) | 临床安全 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [SIDER](sider/研究笔记.md) | 临床安全 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [ClinVar](clinvar/研究笔记.md) | 临床安全 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [GWAS](gwas/研究笔记.md) | 临床安全 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [Open Targets](open_targets/研究笔记.md) | 临床安全 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [ClinicalTrials](clinicaltrials/研究笔记.md) | 临床安全 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [Ontology](ontology/研究笔记.md) | 本体论 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [PDB](pdb/研究笔记.md) | 结构生物学 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [DepMap](depmap/研究笔记.md) | 功能基因组 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [Thera-SAbDab](therasabdab/研究笔记.md) | 抗体模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [SAbDab](sabdab/研究笔记.md) | 抗体模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [IMGT](imgt/研究笔记.md) | 抗体模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [ADCdb](adcdb/研究笔记.md) | 新型模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [PROTAC-DB](protacdb/研究笔记.md) | 新型模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [TPDdb](tpddb/研究笔记.md) | 新型模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [CovBinderInPDB](covbinderinpdb/研究笔记.md) | 新型模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| [DRAMP](dramp/研究笔记.md) | 新型模态 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

---

## 建议整理顺序

### 第一批（核心接驳枢纽，先整理）
1. **UniProt** — 几乎所有库都接驳到这里，优先确保 proteins 表质量
2. **UniChem** — 化合物 ID 翻译官，接驳质量决定药化三库联通效果
3. **ChEMBL** — 药化核心，activities 1921万行需要重点清洗

### 第二批（临床证据链）
4. **ClinVar** → **GWAS** → **Open Targets** → **DrugCentral**

### 第三批（通路机制）
5. **KEGG** → **Reactome** → **GO**

### 第四批（特色模态）
6. 抗体三库：**Thera-SAbDab** → **SAbDab** → **IMGT**
7. 降解剂：**PROTAC-DB** → **TPDdb** → **ADCdb**
8. 其余：**BindingDB** / **STRING** / **DepMap** / **PDB** / **SIDER** / **ClinicalTrials**

---

## 共用参考文件
- [raw-data-规划.md](../raw-data-规划.md) — 铜层/银层建设状态总览
- [silver层表结构参考.md](../silver层表结构参考.md) — 各库完整表结构定义
- [silver层表结构-简洁版.md](../silver层表结构-简洁版.md) — 简洁版表结构
- [silver层库内表关系.md](../silver层库内表关系.md) — 库内表关系图
- [_模板.md](_模板.md) — 研究笔记模板
