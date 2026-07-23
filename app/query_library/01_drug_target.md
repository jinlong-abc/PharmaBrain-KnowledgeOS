# 药物-靶点查询模板

**常见靶点别名对照**（查询时必须转换为标准基因名）：
- CD71 → TFRC
- HER2 → ERBB2
- PD-1 → PDCD1
- PD-L1 → CD274
- CTLA-4 → CTLA4
- CD20 → MS4A1
- CD3 → CD3E（或 CD3D/CD3G）
- VEGF → VEGFA
- TNF-α → TNF
- TNF-α受体 / TNFR1 / TNF受体1 → TNFRSF1A
- TNF-α受体 / TNFR2 / TNF受体2 → TNFRSF1B
- IL-6受体 / IL6R → IL6R
- IL-2受体 / IL2R → IL2RA（或 IL2RB/IL2RG）
- EGFR → EGFR
- ALK → ALK
- BRAF → BRAF
- MEK → MAP2K1（或 MAP2K2）
- BTK → BTK
- CD19 → CD19
- CD38 → CD38
- CD52 → CD52
- LAG-3 → LAG3
- TIM-3 → HAVCR2
- TIGIT → TIGIT

---

## 模板 DT-0：按靶点查所有药物模态（小分子 + 抗体 + ADC）

**触发条件**：用户问某靶点有哪些药物（不限类型）、有哪些药物针对该靶点
**参数**：`gene_name`（标准基因符号，注意别名转换）

```cypher
// 小分子
MATCH (p:Protein)-[r:TARGETS]-(c:Compound)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
RETURN
  'Small molecule'   AS drug_type,
  c.chembl_id        AS drug_id,
  c.pref_name        AS drug_name,
  c.molecule_type    AS molecule_type,
  r.activity_type    AS activity_type,
  r.activity_value   AS activity_value,
  r.activity_unit    AS activity_unit,
  NULL AS est_status,
  NULL AS conditions_approved
UNION ALL
// 抗体
MATCH (a:Antibody)-[r:TARGETS]->(p:Protein)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
RETURN
  'Antibody'         AS drug_type,
  a.antibody_id      AS drug_id,
  a.name             AS drug_name,
  a.antibody_type    AS molecule_type,
  NULL AS activity_type,
  NULL AS activity_value,
  NULL AS activity_unit,
  a.est_status       AS est_status,
  a.conditions_approved AS conditions_approved
UNION ALL
// ADC
MATCH (adc:ADC)-[r:TARGETS]->(p:Protein)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
RETURN
  'ADC'              AS drug_type,
  adc.adc_id         AS drug_id,
  adc.name           AS drug_name,
  NULL AS molecule_type,
  NULL AS activity_type,
  NULL AS activity_value,
  NULL AS activity_unit,
  adc.drug_status    AS est_status,
  NULL AS conditions_approved
```

---

## 模板 DT-1：按靶点基因名查所有靶向小分子（含活性数据）

**触发条件**：用户明确问某基因/蛋白有哪些靶向小分子、化合物、抑制剂
**参数**：`gene_name`（基因符号，如 EGFR、STAT3、TP53；注意别名转换：CD71→TFRC、HER2→ERBB2）

```cypher
MATCH (p:Protein)-[r:TARGETS]-(c:Compound)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
RETURN
  c.chembl_id        AS chembl_id,
  c.pref_name        AS pref_name,
  c.molecule_type    AS molecule_type,
  c.smiles           AS smiles,
  r.activity_type    AS activity_type,
  r.activity_value   AS activity_value,
  r.activity_unit    AS activity_unit
ORDER BY r.activity_value ASC

```

**注意**：pref_name 是药物首选名（如 IMATINIB），部分化合物有值，无值时显示 chembl_id。
活性值越小（如 IC50/Ki 的 nM 值）通常代表结合能力越强。

---

## 模板 DT-2：按靶点查高活性小分子（IC50 < 100 nM）

**触发条件**：用户问某靶点有哪些高活性/强结合化合物、先导化合物
**参数**：`gene_name`（基因符号）

```cypher
MATCH (p:Protein)-[r:TARGETS]-(c:Compound)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
  AND c.molecule_type = 'Small molecule'
  AND r.activity_type IN ['IC50', 'Ki', 'Kd']
  AND r.activity_unit = 'nM'
  AND r.activity_value > 0
  AND r.activity_value < 100
RETURN
  c.chembl_id        AS chembl_id,
  c.pref_name        AS pref_name,
  c.molecule_type    AS molecule_type,
  c.smiles           AS smiles,
  r.activity_type    AS activity_type,
  r.activity_value   AS activity_value,
  r.activity_unit    AS activity_unit
ORDER BY r.activity_value ASC

```

---

## 模板 DT-3：按靶点统计活性类型分布

**触发条件**：用户问某靶点的活性数据概况、有多少化合物、数据分布
**参数**：`gene_name`（基因符号）

```cypher
MATCH (p:Protein)-[r:TARGETS]-(c:Compound)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
  AND c.molecule_type = 'Small molecule'
RETURN
  r.activity_type AS activity_type,
  count(DISTINCT c.chembl_id) AS compound_count,
  min(r.activity_value) AS min_value,
  max(r.activity_value) AS max_value,
  r.activity_unit AS unit
ORDER BY compound_count DESC

```
