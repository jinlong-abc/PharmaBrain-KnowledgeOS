"""
Cypher 生成检索器（策略 B）：LLM 理解用户问题后生成 Cypher 并执行。

失败时抛出 CypherGenerationError，由上层降级到策略 A。
"""
from __future__ import annotations

import json
import re

from neo4j import GraphDatabase

from app.config import get_config
from app.llm.base import BaseLLMProvider

# Neo4j Schema 摘要，作为 LLM 生成 Cypher 的参考
_SCHEMA_SUMMARY = """
## KG Schema 摘要

### 节点类型及实际存在的属性（严格以此为准）
- Protein:       uniprot_id, gene_name, protein_name, organism, seq_length, mass_dalton, ensembl_gene_id, entrez_id, tier
- Compound:      chembl_id, standard_inchi_key, molecule_type, smiles, pref_name（药物首选名，如 IMATINIB、METFORMIN，部分节点有值）
- Disease:       term_id, name, ontology_source
- ADC:           adc_id, name, drug_status, organizations
- Antibody:      antibody_id, name, antibody_type, heavy_chain_isotype, source_db,
                 highest_phase（最高临床期，如 Phase III）, est_status（研发状态：Active/Discontinued/TBC）,
                 conditions_approved（已批准适应症，'na'表示未批准）, conditions_active（在研适应症）,
                 year_recommended（INN命名年份）
- ClinicalTrial: nct_id, title, phase, status, start_date, enrollment
- Variant:       variant_id, rsid, gene_symbol（基因符号，如 STAT3/BRCA1，ClinVar 来源有值）, ncbi_gene_id, chromosome, position, ref_allele, alt_allele, clinical_significance, review_status, source_db
- Pathway:       pathway_id, name, source
- GOTerm:        go_id, name, namespace, definition
- SideEffect:    meddra_cui, meddra_name

### 关系类型
- (Protein)-[:TARGETS]-(Compound)          # 蛋白质-化合物靶点关系（ChEMBL活性数据）
  # 关系属性：activity_type（IC50/Ki/Kd/Inhibition等）, activity_value（数值）, activity_unit（nM/%等）, relation, confidence_score
- (Compound)-[:TESTED_IN]->(ClinicalTrial)  # 化合物参与的临床试验（来自 ChEMBL，10.9万条，覆盖最广）
  # 无额外关系属性，试验详情从 ClinicalTrial 节点取
- (ClinicalTrial)-[:USES_DRUG]->(Compound) # 临床试验使用的药物（来自 Open Targets，补充数据）
  # 关系属性：phase（临床期数，数值如 1.0/2.0/3.0）, status（如 Completed/Recruiting）
- (Protein)-[:ASSOCIATED_WITH]-(Disease)   # 蛋白质-疾病关联
- (Protein)-[:PARTICIPATES_IN]-(Pathway)   # 蛋白质-通路
- (Protein)-[:ANNOTATED_WITH]-(GOTerm)     # 蛋白质-GO注释
- (Protein)-[:ENCODES]-(Protein)           # 基因-蛋白质编码
- (Variant)-[:ASSOCIATED_WITH]-(Disease)   # 变异-疾病
- (Disease)-[:IS_A]-(Disease)              # 疾病本体层级

### 注意
- 查询时用 CONTAINS 做模糊匹配，不要用 =（名称拼写可能不完全一致）
- 蛋白质用 gene_name 或 uniprot_id 查询，如 gene_name CONTAINS 'STAT3'
- 【重要】靶点别名必须转换为标准基因名再查询：CD71→TFRC, HER2→ERBB2, PD-1→PDCD1, PD-L1→CD274, CTLA-4→CTLA4, CD20→MS4A1, VEGF→VEGFA, TNF-α→TNF
- 用户问"有哪些药物"时，必须同时查 Compound（小分子）、Antibody（抗体）、ADC 三种节点，不能只查其中一种
- ClinicalTrial 查询：【必须】一律使用词边界正则 `ct.title =~ '(?i).*\\bKEYWORD\\b.*'`，禁止用 CONTAINS，避免 "sting" 匹配 "testing/fasting"、"fyn" 匹配 "fyna" 等误匹配
- 药物↔临床试验查询：优先用 `(Compound)-[:TESTED_IN]->(ClinicalTrial)`（覆盖最广），也可用反向 `(ClinicalTrial)-[:USES_DRUG]->(Compound)`
- 药物名查询：优先用 `c.pref_name` 字段（全大写英文，如 'METFORMIN'），用 toLower(c.pref_name) CONTAINS 做模糊匹配
- 【重要】中文药物名必须翻译为英文再查询：二甲双胍→metformin，紫杉醇→paclitaxel，阿司匹林→aspirin
- 【重要】不要在 Cypher 中加 LIMIT 子句，系统会自动处理数据量，需要返回全量数据
- 优先返回有意义的属性，不要 RETURN *
- 查询活性数据时一定要包含 r.activity_type, r.activity_value, r.activity_unit

### 标准返回列（必须严格遵守）

**TARGETS 化合物查询**（蛋白靶点→化合物）必须返回以下固定列，不得增删：
```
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

**药物→临床试验查询**（通过 USES_DRUG 边）必须返回：
```
RETURN
  ct.nct_id     AS nct_id,
  ct.title      AS title,
  ct.phase      AS phase,
  ct.status     AS status,
  ct.start_date AS start_date,
  ct.enrollment AS enrollment,
  c.pref_name   AS drug_name,
  r.phase       AS drug_phase,
  r.status      AS drug_status
ORDER BY r.phase DESC
```

**Disease→Protein 查询**必须返回：
```
RETURN p.gene_name AS gene, p.protein_name AS protein_name, p.uniprot_id AS uniprot_id, d.name AS disease
```

**Variant 查询**必须返回：
```
RETURN v.gene_symbol AS gene_symbol, v.rsid AS rsid,
       v.chromosome AS chromosome, v.position AS position,
       v.ref_allele AS ref, v.alt_allele AS alt,
       v.clinical_significance AS clinical_significance, v.review_status AS review_status
```
注：按基因名查变异用 `v.gene_symbol = 'STAT3'`（精确匹配，全大写）

**ClinicalTrial 查询**必须返回：
```
RETURN ct.nct_id AS nct_id, ct.title AS title, ct.phase AS phase,
       ct.status AS status, ct.start_date AS start_date, ct.enrollment AS enrollment
```
"""

_CYPHER_SYSTEM_PROMPT = f"""你是一个 Neo4j Cypher 专家。根据用户的自然语言问题，生成合法的 Cypher 查询语句。

{_SCHEMA_SUMMARY}

要求：
1. 只返回 JSON 格式：{{"cypher": "...", "explanation": "..."}}
2. cypher 字段是可直接执行的 Cypher 语句
3. explanation 字段用中文简述查询意图
4. 不要包含任何其他文字
5. 【重要】禁止使用 $参数占位符（如 $gene_name、$name 等），所有值必须直接内联在语句中
   错误示例：MATCH (p:Protein {{gene_name: $gene_name}})
   正确示例：MATCH (p:Protein) WHERE p.gene_name CONTAINS 'ERBB2'
"""


class CypherGenerationError(Exception):
    pass


class CypherRetriever:

    def __init__(self, llm: BaseLLMProvider, driver=None):
        self.llm = llm
        cfg = get_config()
        self._driver = driver or GraphDatabase.driver(
            cfg["neo4j"]["uri"],
            auth=(cfg["neo4j"]["user"], cfg["neo4j"]["password"]),
        )
        self._max_retries: int = cfg["retrieval"]["cypher_retry"]

    async def query(self, nl_question: str, entity_context: str = "") -> dict:
        """
        将自然语言问题转为 Cypher 并执行。

        参数：
          nl_question:    用户问题（已经过指代消解）
          entity_context: SessionContext.to_context_text() 的输出，注入 user prompt 头部

        返回：
          {
            "cypher":      生成的 Cypher 语句,
            "explanation": LLM 的意图描述,
            "rows":        查询结果列表,
          }

        失败时抛出 CypherGenerationError。
        """
        last_error = ""
        for attempt in range(self._max_retries + 1):
            # 实体背景前置注入（不修改 system prompt，只在 user 消息头部追加）
            prefix = f"{entity_context}\n\n" if entity_context else ""
            prompt = prefix + nl_question
            if last_error:
                prompt += f"\n\n上次生成的 Cypher 执行出错：{last_error}\n请修正后重新生成，注意不要使用 $参数占位符。"

            messages = [
                {"role": "system", "content": _CYPHER_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
            raw = await self.llm.chat(messages)

            try:
                parsed = self._parse_json(raw.text)
            except (ValueError, KeyError) as e:
                last_error = f"JSON 解析失败：{e}"
                continue

            cypher = parsed.get("cypher", "")
            explanation = parsed.get("explanation", "")

            # 强制去除末尾 LIMIT N（LLM 有时会无视指令加上）
            cypher = re.sub(r'\s+LIMIT\s+\d+\s*$', '', cypher.strip(), flags=re.IGNORECASE)

            # 检测参数占位符，禁止带 $param 的 Cypher 执行
            if re.search(r'\$\w+', cypher):
                last_error = f"Cypher 包含参数占位符（如 $gene_name），必须将值直接内联。错误语句：{cypher[:200]}"
                continue

            try:
                rows = self._execute(cypher)
                return {"cypher": cypher, "explanation": explanation, "rows": rows}
            except CypherGenerationError as e:
                last_error = str(e)

        raise CypherGenerationError(f"Cypher 生成/执行失败（已重试 {self._max_retries} 次）：{last_error}")

    def _execute(self, cypher: str) -> list[dict]:
        try:
            with self._driver.session() as session:
                result = session.run(cypher)
                return [dict(r) for r in result]
        except Exception as e:
            raise CypherGenerationError(f"Cypher 执行失败：{e}") from e

    @staticmethod
    def _parse_json(raw: str) -> dict:
        # 尝试直接解析，或从代码块中提取
        raw = raw.strip()
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
        if match:
            raw = match.group(1)
        return json.loads(raw)

    def close(self):
        self._driver.close()
