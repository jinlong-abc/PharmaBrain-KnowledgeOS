"""
Disease 节点导出器。

来源：ontology.db — terms 表，过滤已废弃条目
输出：csv/nodes/diseases.csv

节点设计参考：after_silver/按节点整理分析/07_Disease节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT term_id, source, name, definition
    FROM terms
    WHERE is_obsolete = 0 OR is_obsolete IS NULL
"""


def _normalize_disease_id(raw: str) -> str | None:
    """
    将 ontology.db 中的 term_id 归一化为统一格式，跳过无法归一化的条目。

    规则：
      efo:EFO_0000001  → EFO:0000001   （EFO 标准格式）
      MONDO:0000001    → MONDO:0000001  （已是标准，保留）
      MeSH:D000001     → MeSH:D000001   （保留）
      HP:0000001       → HP:0000001     （保留）
      Orphanet:XXXXXX  → Orphanet:XXXXXX（保留）
      http://...       → None（跳过，无可靠短 ID）
      AfPO:...         → None（跳过，非疾病本体）
      NCBITaxon:...    → None（跳过）
      UBERON:...       → None（跳过）

    另外剥离来自 hierarchy 表的 {source="..."} 注释，例如：
      MONDO:0006895 {source="NCIT:C3489"}  → MONDO:0006895
    """
    if not raw:
        return None
    # 剥离 {source="..."} 等注释（ontology hierarchy 表里的元数据）
    if "{" in raw:
        raw = raw.split("{")[0].strip()
    if not raw:
        return None
    # EFO 存储为 efo:EFO_XXXXXXX → EFO:XXXXXXX
    if raw.startswith("efo:EFO_"):
        return "EFO:" + raw[len("efo:EFO_"):]
    # 跳过 URL 形式
    if raw.startswith("http://") or raw.startswith("https://"):
        return None
    # 跳过非疾病本体
    for skip_prefix in ("AfPO:", "NCBITaxon:", "UBERON:", "BFO:", "RO:"):
        if raw.startswith(skip_prefix):
            return None
    # 其他格式（MONDO, MeSH, HP, Orphanet 等）保留
    return raw


class DiseaseExporter(BaseNodeExporter):
    node_label = "Disease"
    output_file = "diseases.csv"
    silver_db = "ontology"

    def header(self) -> list[str]:
        return [
            ":ID(Disease)",
            "term_id",
            "name",
            "ontology_source",
            "definition",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("ontology").execute(_SQL)
        seen: set[str] = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                norm_id = _normalize_disease_id(r["term_id"] or "")
                if not norm_id or norm_id in seen:
                    continue
                seen.add(norm_id)
                yield [
                    norm_id,                # :ID
                    norm_id,
                    r["name"] or "",
                    r["source"] or "",
                    r["definition"] or "",
                    "Disease",
                ]
