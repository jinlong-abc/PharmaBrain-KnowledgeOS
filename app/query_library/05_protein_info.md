# 蛋白质功能信息查询模板

## 模板 PI-1：查蛋白的通路和 GO 功能注释

**触发条件**：用户问某蛋白/基因参与哪些通路、有什么功能
**参数**：`gene_name`（基因符号，如 TP53、BRCA1、EGFR）

```cypher
MATCH (p:Protein)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
WITH p LIMIT 50
OPTIONAL MATCH (p)-[:PARTICIPATES_IN]->(pw:Pathway)
OPTIONAL MATCH (p)-[:ANNOTATED_WITH]->(go:GOTerm)
  WHERE go.namespace IN ['biological_process', 'molecular_function']
RETURN
  p.gene_name AS gene,
  p.protein_name AS protein_name,
  p.uniprot_id AS uniprot_id,
  collect(DISTINCT pw.name)[0..15] AS pathways,
  collect(DISTINCT {name: go.name, namespace: go.namespace})[0..15] AS go_terms
```

---

## 模板 PI-2：查蛋白的亚细胞定位

**触发条件**：用户问某蛋白在细胞哪个部位/亚细胞定位
**参数**：`gene_name`

```cypher
MATCH (p:Protein)-[:LOCATED_IN]->(loc)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
RETURN
  p.gene_name AS gene,
  p.uniprot_id AS uniprot_id,
  collect(DISTINCT loc.name) AS locations
```

---

## 模板 PI-3：查蛋白基本信息

**触发条件**：用户问某蛋白/基因的基本信息、序列长度、分类
**参数**：`gene_name`

```cypher
MATCH (p:Protein)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
RETURN
  p.gene_name AS gene_name,
  p.protein_name AS protein_name,
  p.uniprot_id AS uniprot_id,
  p.organism AS organism,
  p.seq_length AS seq_length,
  p.mass_dalton AS mass_dalton,
  p.ensembl_gene_id AS ensembl_gene_id,
  p.entrez_id AS entrez_id,
  p.tier AS tier

```
