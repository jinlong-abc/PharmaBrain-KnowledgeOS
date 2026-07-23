# ClinicalTrial 银层扩展清单
# KG链接键: nct_id（ClinicalTrial 节点主键）
# 银层文件: data/silver/clinicaltrials.db

---

GROUP 干预措施详情  →  interventions
  触发: 还可以问"这个试验用的什么药"、"干预措施"、"药物描述"
  字段: intervention_type（DRUG/BIOLOGICAL）, name（药物名）, description（描述，87.6%有值）
  SQL:
    SELECT intervention_type, name, description
    FROM interventions
    WHERE nct_id=?
    ORDER BY intervention_type

---

GROUP MeSH 标准术语  →  mesh_terms
  触发: 还可以问"这个试验针对什么疾病"（需标准化术语）、"干预药物的 MeSH 名"
  字段: mesh_category（condition/intervention）, mesh_term
  SQL:
    SELECT mesh_category, mesh_term
    FROM mesh_terms
    WHERE nct_id=?
    ORDER BY mesh_category, mesh_term

---

GROUP 适应症原文（自由文本）  →  conditions
  触发: 还可以问"试验适应症"（需原始描述）
  字段: name（自由文本疾病名）
  ⚠️ 非标准化，接驳 Disease 节点请优先用 mesh_terms（condition 类）
  SQL:
    SELECT name
    FROM conditions
    WHERE nct_id=?
    ORDER BY name
