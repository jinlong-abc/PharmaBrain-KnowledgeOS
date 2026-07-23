"""
GOTermTextBuilder：为 go_terms 集合生成 TextRecord。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (g:GOTerm)
OPTIONAL MATCH (p:Protein)-[:ANNOTATED_WITH]->(g)
RETURN
  g.go_id AS go_id,
  g.name AS name,
  g.namespace AS namespace,
  g.definition AS definition,
  count(DISTINCT p) AS protein_count
"""

_NAMESPACE_CN: dict[str, str] = {
    "biological_process": "生物过程",
    "molecular_function": "分子功能",
    "cellular_component": "细胞组分",
}


class GOTermTextBuilder(BaseTextBuilder):
    collection_name = "go_terms"

    def build(self) -> Iterator[TextRecord]:
        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            go_id: str | None = rec.get("go_id")
            if not go_id:
                continue

            name: str | None = rec.get("name")
            namespace: str | None = rec.get("namespace")
            definition: str | None = rec.get("definition")
            protein_count: int = rec.get("protein_count") or 0

            namespace_cn = _NAMESPACE_CN.get(namespace or "", namespace or "")

            sentences: list[str] = []

            # 主句
            if name and namespace_cn:
                sentences.append(f"{name}（{go_id}）属于{namespace_cn}。")
            elif name:
                sentences.append(f"{name}（{go_id}）。")
            else:
                sentences.append(f"{go_id}。")

            if definition:
                sentences.append(f"定义：{self.trunc(definition, 300)}")

            if protein_count:
                sentences.append(f"注释蛋白数：{protein_count}个。")

            text = "\n".join(sentences)

            payload: dict = {
                "go_id": go_id,
                "name": name,
                "namespace": namespace,
            }

            yield TextRecord(id=str(go_id), text=text, payload=payload)
