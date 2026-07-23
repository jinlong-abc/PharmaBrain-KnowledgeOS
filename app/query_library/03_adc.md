# ADC 查询模板

ADC 节点现已包含完整关系边：
- `(ADC)-[:TARGETS]->(Protein)`：抗体靶点
- `(ADC)-[:CARRIES]->(Payload)`：有效载荷
- ADC 节点属性：`linker_name`、`dar`、`drug_status`、`antibody_name`、`organization`

---

## 模板 ADC-1：查某 ADC 的靶点

**触发条件**：用户问某 ADC 的靶点、作用靶标、针对什么抗原
**参数**：`adc_name_keyword`

```cypher
MATCH (a:ADC)-[:TARGETS]->(p:Protein)
WHERE toLower(a.name) CONTAINS toLower('ADC_NAME_KEYWORD_PLACEHOLDER')
RETURN
  a.name        AS adc_name,
  a.drug_status AS status,
  p.gene_name   AS target_gene,
  p.protein_name AS target_protein,
  p.uniprot_id  AS uniprot_id
```

---

## 模板 ADC-2：查某 ADC 的 payload（有效载荷）

**触发条件**：用户问某 ADC 的 payload、载荷、毒素、细胞毒素是什么
**参数**：`adc_name_keyword`

```cypher
MATCH (a:ADC)-[:CARRIES]->(pay:Payload)
WHERE toLower(a.name) CONTAINS toLower('ADC_NAME_KEYWORD_PLACEHOLDER')
RETURN
  a.name              AS adc_name,
  pay.name            AS payload_name,
  pay.mechanism_class AS mechanism_class,
  pay.mechanism_detail AS mechanism_detail,
  pay.molecular_formula AS formula,
  pay.has_structure   AS has_smiles
```

---

## 模板 ADC-3：查某 ADC 的 linker（连接子）

**触发条件**：用户问某 ADC 的 linker、连接子、连接臂是什么，是否可裂解
**参数**：`adc_name_keyword`

```cypher
MATCH (a:ADC)
WHERE toLower(a.name) CONTAINS toLower('ADC_NAME_KEYWORD_PLACEHOLDER')
RETURN
  a.name         AS adc_name,
  a.linker_name  AS linker_name,
  a.dar          AS drug_antibody_ratio,
  a.drug_status  AS status
```

---

## 模板 ADC-4：查某 ADC 的完整组成（靶点 + payload + linker）

**触发条件**：用户问某 ADC 的结构、组成、完整信息、linker 和 payload
**参数**：`adc_name_keyword`

```cypher
MATCH (a:ADC)
WHERE toLower(a.name) CONTAINS toLower('ADC_NAME_KEYWORD_PLACEHOLDER')
OPTIONAL MATCH (a)-[:TARGETS]->(p:Protein)
OPTIONAL MATCH (a)-[:CARRIES]->(pay:Payload)
RETURN
  a.name              AS adc_name,
  a.antibody_name     AS antibody,
  p.gene_name         AS target_gene,
  p.protein_name      AS target_protein,
  pay.name            AS payload_name,
  pay.mechanism_class AS payload_mechanism,
  a.linker_name       AS linker_name,
  a.dar               AS dar,
  a.drug_status       AS status,
  a.organization      AS organization
```

---

## 模板 ADC-5：按靶点查所有 ADC

**触发条件**：用户问针对某靶点的 ADC 有哪些（如 HER2 ADC、TROP2 ADC）
**参数**：`target_keyword`（靶点基因名或蛋白名，如 ERBB2、HER2、TACSTD2、TROP2）

```cypher
MATCH (a:ADC)-[:TARGETS]->(p:Protein)
WHERE toLower(p.gene_name) CONTAINS toLower('TARGET_KEYWORD_PLACEHOLDER')
   OR toLower(p.protein_name) CONTAINS toLower('TARGET_KEYWORD_PLACEHOLDER')
OPTIONAL MATCH (a)-[:CARRIES]->(pay:Payload)
RETURN
  a.name         AS adc_name,
  p.gene_name    AS target_gene,
  pay.name       AS payload_name,
  a.linker_name  AS linker_name,
  a.dar          AS dar,
  a.drug_status  AS status
ORDER BY a.drug_status
```

---

## 模板 ADC-6：按 payload 类型查 ADC

**触发条件**：用户问用了某类 payload 的 ADC（如 MMAE ADC、DXd ADC、auristatin ADC）
**参数**：`payload_keyword`

```cypher
MATCH (a:ADC)-[:CARRIES]->(pay:Payload)
WHERE toLower(pay.name) CONTAINS toLower('PAYLOAD_KEYWORD_PLACEHOLDER')
   OR toLower(pay.mechanism_class) CONTAINS toLower('PAYLOAD_KEYWORD_PLACEHOLDER')
RETURN
  a.name        AS adc_name,
  pay.name      AS payload_name,
  a.drug_status AS status,
  a.organization AS organization
ORDER BY a.drug_status
```

---

## 模板 ADC-7：查所有已获批上市 ADC 及其组成

**触发条件**：用户问有哪些已上市的 ADC 药物
**参数**：无

```cypher
MATCH (a:ADC)
WHERE a.drug_status CONTAINS 'Approved'
OPTIONAL MATCH (a)-[:TARGETS]->(p:Protein)
OPTIONAL MATCH (a)-[:CARRIES]->(pay:Payload)
RETURN
  a.name        AS adc_name,
  p.gene_name   AS target_gene,
  pay.name      AS payload_name,
  a.linker_name AS linker_name,
  a.dar         AS dar,
  a.drug_status AS status
ORDER BY a.name
```

---

## 模板 ADC-8：按研发阶段查 ADC

**触发条件**：用户问某期临床的 ADC 有哪些
**参数**：`phase_keyword`（如 Phase 3、Phase 1、Approved）

```cypher
MATCH (a:ADC)
WHERE a.drug_status CONTAINS 'PHASE_KEYWORD_PLACEHOLDER'
OPTIONAL MATCH (a)-[:TARGETS]->(p:Protein)
OPTIONAL MATCH (a)-[:CARRIES]->(pay:Payload)
RETURN
  a.name        AS adc_name,
  p.gene_name   AS target_gene,
  pay.name      AS payload_name,
  a.drug_status AS status,
  a.organization AS organization
ORDER BY a.name
```
