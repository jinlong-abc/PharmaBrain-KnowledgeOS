# 疾病-药物查询模板

## 模板 DD-1：按疾病查关联蛋白靶点

**触发条件**：用户问某疾病涉及哪些蛋白靶点/基因
**参数**：`disease_keyword`（疾病关键词，如 lung cancer、breast cancer、leukemia）

```cypher
MATCH (p:Protein)-[:ASSOCIATED_WITH]->(d:Disease)
WHERE d.name CONTAINS 'DISEASE_KEYWORD_PLACEHOLDER'
RETURN
  p.gene_name AS gene,
  p.protein_name AS protein_name,
  p.uniprot_id AS uniprot_id,
  d.name AS disease
ORDER BY p.gene_name

```

---

## 模板 DD-2：按疾病查靶点，再查靶点的活性化合物

**触发条件**：用户问某疾病有哪些化合物/药物（通过靶点关联）
**参数**：`disease_keyword`（疾病关键词）

```cypher
MATCH (p:Protein)-[:ASSOCIATED_WITH]->(d:Disease)
WHERE d.name CONTAINS 'DISEASE_KEYWORD_PLACEHOLDER'
WITH p LIMIT 50
MATCH (p)-[r:TARGETS]-(c:Compound)
WHERE c.molecule_type = 'Small molecule'
  AND r.activity_type IN ['IC50', 'Ki', 'Kd']
  AND r.activity_value IS NOT NULL
  AND r.activity_value > 0
RETURN
  p.gene_name AS target_gene,
  c.chembl_id AS chembl_id,
  r.activity_type AS activity_type,
  r.activity_value AS activity_value,
  r.activity_unit AS activity_unit
ORDER BY r.activity_value ASC

```

---

## 模板 DD-3：按疾病查相关变异

**触发条件**：用户问某疾病相关的基因变异/突变/SNP
**参数**：`disease_keyword`（疾病关键词）

```cypher
MATCH (v:Variant)-[:ASSOCIATED_WITH]->(d:Disease)
WHERE d.name CONTAINS 'DISEASE_KEYWORD_PLACEHOLDER'
RETURN
  v.rsid AS rsid,
  v.chromosome AS chromosome,
  v.position AS position,
  v.ref_allele AS ref,
  v.alt_allele AS alt,
  v.clinical_significance AS clinical_significance,
  d.name AS disease
ORDER BY v.clinical_significance

```
