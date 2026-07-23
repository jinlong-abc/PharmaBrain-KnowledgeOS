# Compound 银层扩展清单
# KG链接键: inchikey（Compound 节点主键）
# 银层文件: data/silver/drugcentral.db

---

GROUP 不良反应（FAERS 信号）  →  adverse_events
  触发: 还可以问"副作用"、"不良反应"、"安全性"、"AE"
  字段: meddra_term（不良事件名）, llr（统计显著性）, case_count（报告案例数）, subgroup
  subgroup 说明: NULL=全体人群, ger=老年, female=女性, male=男性, ped=儿科
  SQL:
    SELECT ae.meddra_term, ae.llr, ae.case_count, ae.subgroup
    FROM drugs d
    JOIN adverse_events ae ON d.struct_id = ae.struct_id
    WHERE d.inchikey=?
      AND ae.drug_ae = 1
      AND ae.llr > ae.llr_threshold
    ORDER BY ae.llr DESC
    LIMIT 20

---

GROUP 作用机制靶点（MOA 核心集）  →  drug_target_interactions
  触发: 还可以问"作用机制"、"靶点"（需高可信证据）
  字段: gene（基因名）, uniprot_id, act_type, act_value, action_type（INHIBITOR/AGONIST 等）
  ⚠️ action_type 仅 20.8% 有值；moa=1 表示文献确认的作用机制靶点（高质量）
  SQL:
    SELECT dti.gene, dti.uniprot_id, dti.act_type, dti.act_value, dti.action_type
    FROM drugs d
    JOIN drug_target_interactions dti ON d.struct_id = dti.struct_id
    WHERE d.inchikey=?
      AND dti.moa = 1
      AND dti.organism = 'Homo sapiens'
    ORDER BY dti.act_value DESC NULLS LAST

---

GROUP 适应症（DrugCentral 来源）  →  indications
  触发: 还可以问"适应症"（补充 KG 中 ChEMBL 已有的适应症）
  字段: concept_name（适应症名称）, umls_cui
  SQL:
    SELECT DISTINCT i.concept_name, i.umls_cui
    FROM drugs d
    JOIN indications i ON d.struct_id = i.struct_id
    WHERE d.inchikey=?
      AND i.concept_name IS NOT NULL
    ORDER BY i.concept_name

---

## 不可查说明

- **药代动力学属性（PK/PD）**: pharmacology 表 100% NULL，实为空表，不可用
- **分子量/LogP**: drugs 表的 mw/logp 全为 NULL，需从 ChEMBL 获取
