"""
图遍历检索器（策略 A）：从一个已知节点出发，沿预设路径展开邻居。

每条"展开路径"对应一类典型查询，例如：
  - 蛋白 → 靶向药物
  - 蛋白 → 关联疾病
  - 疾病 → 在研 ADC
  - 化合物 → 副作用

所有路径均在 EXPAND_TEMPLATES 中定义，易于扩展。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from neo4j import GraphDatabase

from app.config import get_config


@dataclass
class GraphNode:
    label: str
    props: dict


@dataclass
class GraphResult:
    start_node: GraphNode
    path_name: str
    neighbors: list[GraphNode] = field(default_factory=list)
    cypher_used: str = ""


# ── 预设展开路径 ───────────────────────────────────────────────────
# 格式：
#   path_name        : 可读名称（用于结果标注）
#   start_label      : 起点节点类型
#   start_id_field   : 起点的 ID 属性名
#   cypher           : 完整 Cypher，用 $start_id 代入起点 ID
#   result_keys      : RETURN 的变量名列表
EXPAND_TEMPLATES: list[dict] = [
    {
        "path_name": "蛋白→靶向化合物（含亲和力）",
        "start_label": "Protein",
        "start_id_field": "uniprot_id",
        "cypher": """
            MATCH (p:Protein {uniprot_id: $start_id})-[r:TARGETS]-(c:Compound)
            RETURN c.chembl_id     AS chembl_id,
                   c.molecule_type AS molecule_type,
                   c.smiles        AS smiles,
                   r.activity_type  AS activity_type,
                   r.activity_value AS activity_value,
                   r.activity_unit  AS activity_unit
            ORDER BY r.activity_value ASC
        """,
        "result_keys": ["chembl_id", "molecule_type", "smiles", "activity_type", "activity_value", "activity_unit"],
    },
    {
        "path_name": "蛋白→靶向ADC",
        "start_label": "Protein",
        "start_id_field": "uniprot_id",
        "cypher": """
            MATCH (p:Protein {uniprot_id: $start_id})<-[:TARGETS]-(a:ADC)
            OPTIONAL MATCH (a)-[:HAS_INDICATION]->(d:Disease)
            RETURN a.name AS name, a.adc_id AS id, a.drug_status AS status,
                   collect(DISTINCT d.name)[0..5] AS indications
            LIMIT 20
        """,
        "result_keys": ["name", "id", "status", "indications"],
    },
    {
        "path_name": "蛋白→关联疾病",
        "start_label": "Protein",
        "start_id_field": "uniprot_id",
        "cypher": """
            MATCH (p:Protein {uniprot_id: $start_id})-[:ASSOCIATED_WITH]->(d:Disease)
            RETURN d.name AS name, d.term_id AS id
            LIMIT 20
        """,
        "result_keys": ["name", "id"],
    },
    {
        "path_name": "蛋白→通路",
        "start_label": "Protein",
        "start_id_field": "uniprot_id",
        "cypher": """
            MATCH (p:Protein {uniprot_id: $start_id})-[:PARTICIPATES_IN]->(pw:Pathway)
            RETURN pw.name AS name, pw.pathway_id AS id
            LIMIT 10
        """,
        "result_keys": ["name", "id"],
    },
    {
        "path_name": "疾病→在研ADC",
        "start_label": "Disease",
        "start_id_field": "term_id",
        "cypher": """
            MATCH (d:Disease {term_id: $start_id})<-[:HAS_INDICATION]-(a:ADC)
            OPTIONAL MATCH (a)-[:TARGETS]->(p:Protein)
            RETURN a.name AS name, a.adc_id AS id, a.drug_status AS status,
                   collect(DISTINCT p.gene_name)[0..5] AS targets
            LIMIT 20
        """,
        "result_keys": ["name", "id", "status", "targets"],
    },
    {
        "path_name": "疾病→关联蛋白",
        "start_label": "Disease",
        "start_id_field": "term_id",
        "cypher": """
            MATCH (d:Disease {term_id: $start_id})<-[:ASSOCIATED_WITH]-(p:Protein)
            RETURN p.gene_name AS name, p.uniprot_id AS id, p.protein_name AS full_name
            LIMIT 20
        """,
        "result_keys": ["name", "id", "full_name"],
    },
    {
        "path_name": "化合物→适应症",
        "start_label": "Compound",
        "start_id_field": "chembl_id",
        "cypher": """
            MATCH (c:Compound {chembl_id: $start_id})-[:HAS_INDICATION]->(d:Disease)
            RETURN d.name AS name, d.term_id AS id
            LIMIT 20
        """,
        "result_keys": ["name", "id"],
    },
    {
        "path_name": "化合物→副作用",
        "start_label": "Compound",
        "start_id_field": "chembl_id",
        "cypher": """
            MATCH (c:Compound {chembl_id: $start_id})-[:HAS_SIDE_EFFECT]->(se:SideEffect)
            RETURN se.meddra_name AS name, se.meddra_cui AS id
            LIMIT 20
        """,
        "result_keys": ["name", "id"],
    },
    {
        "path_name": "ADC→靶点+适应症",
        "start_label": "ADC",
        "start_id_field": "adc_id",
        "cypher": """
            MATCH (a:ADC {adc_id: $start_id})
            OPTIONAL MATCH (a)-[:TARGETS]->(p:Protein)
            OPTIONAL MATCH (a)-[:HAS_INDICATION]->(d:Disease)
            RETURN a.name AS adc_name, a.drug_status AS status,
                   collect(DISTINCT p.gene_name)[0..5] AS targets,
                   collect(DISTINCT d.name)[0..5] AS indications
            LIMIT 1
        """,
        "result_keys": ["adc_name", "status", "targets", "indications"],
    },
]

# 建立索引：start_label → 对应模板列表
_TEMPLATE_INDEX: dict[str, list[dict]] = {}
for _t in EXPAND_TEMPLATES:
    _TEMPLATE_INDEX.setdefault(_t["start_label"], []).append(_t)


class GraphRetriever:

    def __init__(self, driver=None):
        cfg = get_config()
        self._driver = driver or GraphDatabase.driver(
            cfg["neo4j"]["uri"],
            auth=(cfg["neo4j"]["user"], cfg["neo4j"]["password"]),
        )
        self._max_depth: int = cfg["retrieval"]["graph_max_depth"]

    def expand(
        self,
        node_id: str,
        node_label: str,
        path_names: list[str] | None = None,
    ) -> list[GraphResult]:
        """
        从指定节点出发，运行所有匹配的展开模板。

        node_id:    节点 ID 值（如 uniprot_id = 'P04637'）
        node_label: 节点类型（如 'Protein'）
        path_names: 只运行指定名称的路径，None = 全部
        """
        templates = _TEMPLATE_INDEX.get(node_label, [])
        if path_names:
            templates = [t for t in templates if t["path_name"] in path_names]

        results: list[GraphResult] = []
        with self._driver.session() as session:
            for tmpl in templates:
                rows = session.run(tmpl["cypher"], start_id=node_id).data()
                if not rows:
                    continue
                neighbors = [GraphNode(label="result", props=row) for row in rows]
                results.append(GraphResult(
                    start_node=GraphNode(label=node_label, props={"id": node_id}),
                    path_name=tmpl["path_name"],
                    neighbors=neighbors,
                    cypher_used=tmpl["cypher"].strip(),
                ))
        return results

    def close(self):
        self._driver.close()
