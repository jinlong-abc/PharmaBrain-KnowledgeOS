# 临床试验查询模板

**ClinicalTrial 节点属性**：nct_id, title, phase, status, start_date, enrollment

**status 实际取值**（严格区分大小写，必须完全匹配）：
- `COMPLETED` — 已完成
- `RECRUITING` — 招募中
- `NOT_YET_RECRUITING` — 尚未招募
- `ACTIVE_NOT_RECRUITING` — 进行中但不招募
- `TERMINATED` — 终止
- `WITHDRAWN` — 撤回
- `SUSPENDED` — 暂停

**四种查询路径**：
1. **标题关键词**（CT-1 ~ CT-4）：通过 `ct.title` 正则匹配，适合靶点/疾病关键词
2. **靶点→试验**（CT-7，首选）：`(Protein)-[:TARGETS]-(Compound)-[:TESTED_IN]->(ClinicalTrial)`，已知靶点找相关临床试验
3. **药物→试验**（CT-5）：`(Compound)-[:TESTED_IN]->(ClinicalTrial)`，已知药物名找试验
4. **试验→药物**（CT-6）：`(ClinicalTrial)-[:USES_DRUG]->(Compound)`，已知 NCT 号找药物

**重要**：
- 关键词必须用英文。中文药物名需转为英文，如 二甲双胍→metformin，阿司匹林→aspirin，紫杉醇→paclitaxel，STING靶点→STING。
- 【必须】标题匹配一律使用正则词边界，禁止用 CONTAINS，避免 "sting" 匹配 "testing/fasting"、"fyn" 匹配 "fyna" 等误匹配：
  `ct.title =~ '(?i).*\\bKEYWORD_PLACEHOLDER\\b.*'`
- 多词关键词（如 breast cancer）每个词分别加词边界，或用 CONTAINS 匹配整个短语。
- 药物名查询（CT-5）：pref_name 全大写英文，用 toLower() CONTAINS 做模糊匹配。

---

## 模板 CT-1：按关键词查所有临床试验

**触发条件**：用户问某药物/疾病/靶点有哪些临床试验（不限状态）
**参数**：`keyword`（英文关键词，如 metformin、STING、HER2、breast cancer）

```cypher
MATCH (ct:ClinicalTrial)
WHERE ct.title =~ '(?i).*\\bKEYWORD_PLACEHOLDER\\b.*'
RETURN
  ct.nct_id     AS nct_id,
  ct.title      AS title,
  ct.phase      AS phase,
  ct.status     AS status,
  ct.start_date AS start_date,
  ct.enrollment AS enrollment
ORDER BY ct.phase, ct.status
```

---

## 模板 CT-2：查已完成或进行中的临床试验

**触发条件**：用户问某关键词相关的"通过的/已完成的/进行中的"临床试验
**参数**：`keyword`（英文关键词）

```cypher
MATCH (ct:ClinicalTrial)
WHERE ct.title =~ '(?i).*\\bKEYWORD_PLACEHOLDER\\b.*'
  AND ct.status IN ['COMPLETED', 'ACTIVE_NOT_RECRUITING', 'RECRUITING']
RETURN
  ct.nct_id     AS nct_id,
  ct.title      AS title,
  ct.phase      AS phase,
  ct.status     AS status,
  ct.start_date AS start_date,
  ct.enrollment AS enrollment
ORDER BY ct.phase, ct.start_date DESC
```

---

## 模板 CT-3：查招募中/即将招募的临床试验

**触发条件**：用户问正在招募/在做的临床试验
**参数**：`keyword`（英文关键词）

```cypher
MATCH (ct:ClinicalTrial)
WHERE ct.title =~ '(?i).*\\bKEYWORD_PLACEHOLDER\\b.*'
  AND ct.status IN ['RECRUITING', 'NOT_YET_RECRUITING', 'ACTIVE_NOT_RECRUITING']
RETURN
  ct.nct_id     AS nct_id,
  ct.title      AS title,
  ct.phase      AS phase,
  ct.status     AS status,
  ct.start_date AS start_date,
  ct.enrollment AS enrollment
ORDER BY ct.phase
```

---

## 模板 CT-5：按药物名查临床试验（TESTED_IN，首选）

**触发条件**：用户问某具体药物（如二甲双胍、伊马替尼）参与了哪些临床试验
**参数**：`drug_name`（英文药物名，如 metformin、imatinib、paclitaxel）
**优点**：来自 ChEMBL 官方映射，覆盖最广（10.9万条），比标题匹配更精准

```cypher
MATCH (c:Compound)-[:TESTED_IN]->(ct:ClinicalTrial)
WHERE toLower(c.pref_name) CONTAINS 'DRUG_NAME_PLACEHOLDER'
RETURN
  ct.nct_id     AS nct_id,
  ct.title      AS title,
  ct.phase      AS phase,
  ct.status     AS status,
  ct.start_date AS start_date,
  ct.enrollment AS enrollment,
  c.pref_name   AS drug_name
ORDER BY ct.phase, ct.status
```

---

## 模板 CT-6：已知 NCT 号查该试验用了哪些药物

**触发条件**：用户已知某个临床试验的 NCT 号，想查该试验用了什么药、药物结构等信息
**参数**：`nct_id`（如 NCT02417753）

```cypher
MATCH (c:Compound)-[:TESTED_IN]->(ct:ClinicalTrial {nct_id: 'NCT_ID_PLACEHOLDER'})
RETURN
  c.chembl_id     AS chembl_id,
  c.pref_name     AS pref_name,
  c.molecule_type AS molecule_type,
  c.smiles        AS smiles
```

---

## 模板 CT-7：已知靶点查相关小分子临床试验（Protein→Compound→ClinicalTrial，首选）

**触发条件**：用户问某靶点/基因有哪些药物上临床、该靶点的临床进展，如"STAT3有哪些上临床的药物""EGFR相关临床试验"
**参数**：`gene_name`（基因符号，如 STAT3、EGFR、TFRC；注意别名：CD71→TFRC, HER2→ERBB2 等）
**优点**：OT_CLINICAL 边来自 Open Targets known_drug，只含临床证据支持的药物-靶点关系，不含体外活性噪声（避免 curcumin 等 PAINS 污染）
**注意**：
- 仅覆盖小分子（Compound）；抗体/ADC 另用 DT-0 查
- OT_CLINICAL 边属性：`max_phase`（最高临床期）、`moa`（作用机制）、`indication`（适应症）
- 若结果为空，说明该靶点在 Open Targets 中无小分子临床药物记录（如 STAT3 的临床药物 DANVATIRSEN 是 ASO 非小分子）

```cypher
MATCH (p:Protein)-[ot:OT_CLINICAL]->(c:Compound)-[:TESTED_IN]->(ct:ClinicalTrial)
WHERE p.gene_name CONTAINS 'GENE_NAME_PLACEHOLDER'
  AND p.organism = 'Homo sapiens'
RETURN
  ct.nct_id      AS nct_id,
  ct.title       AS title,
  ct.phase       AS phase,
  ct.status      AS status,
  ct.start_date  AS start_date,
  ct.enrollment  AS enrollment,
  c.chembl_id    AS compound_id,
  c.pref_name    AS drug_name,
  ot.max_phase   AS ot_max_phase,
  ot.moa         AS mechanism_of_action,
  ot.indication  AS ot_indication
ORDER BY ct.phase DESC, ct.status
```

---

## 模板 CT-4：按期数和关键词查临床试验

**触发条件**：用户指定临床期数（一期/二期/三期）和关键词
**参数**：`keyword`，`phase_keyword`（如 PHASE3、PHASE2、PHASE1）

```cypher
MATCH (ct:ClinicalTrial)
WHERE ct.title =~ '(?i).*\\bKEYWORD_PLACEHOLDER\\b.*'
  AND ct.phase CONTAINS 'PHASE_KEYWORD_PLACEHOLDER'
RETURN
  ct.nct_id     AS nct_id,
  ct.title      AS title,
  ct.phase      AS phase,
  ct.status     AS status,
  ct.start_date AS start_date,
  ct.enrollment AS enrollment
ORDER BY ct.status
```
