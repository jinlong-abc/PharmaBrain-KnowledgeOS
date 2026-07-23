"""
AnnotatedWith 边导出器：Protein → GOTerm。

来源：uniprot.xrefs WHERE db_name='GO'
（GO 注释不在 annotations 表，而在 xrefs 表）
properties 字段格式：'GoTerm=F:protein binding; GoEvidenceType=IBA:GO_Central'
仅限人类蛋白（Homo sapiens reviewed Swiss-Prot）。

边设计参考：KG全局边设计.md
"""
import re
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_HUMAN_ACCESSION_SQL = """
    SELECT DISTINCT accession
    FROM proteins
    WHERE entry_type = 'UniProtKB reviewed (Swiss-Prot)'
      AND organism LIKE '%Homo sapiens%'
"""

_XREF_GO_SQL = """
    SELECT accession, external_id, properties
    FROM xrefs
    WHERE db_name = 'GO'
"""

_EVD_RE = re.compile(r"GoEvidenceType=([^;]+)")


class AnnotatedWithExporter(BaseEdgeExporter):
    edge_type = "ANNOTATED_WITH"
    output_file = "annotated_with.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(GOTerm)",
            ":TYPE",
            "evidence_code",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        human_accs = {
            r[0]
            for r in self.db("uniprot").execute(_HUMAN_ACCESSION_SQL).fetchall()
        }
        self.log.info(f"Loaded {len(human_accs):,} human UniProt accessions")

        cur = self.db("uniprot").execute(_XREF_GO_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                acc = r[0]
                if acc not in human_accs:
                    continue
                go_id = r[1]       # e.g. GO:0005515
                props = r[2] or ""
                m = _EVD_RE.search(props)
                evidence_code = m.group(1).strip() if m else ""
                key = (acc, go_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [acc, go_id, "ANNOTATED_WITH", evidence_code, "UniProt-GO"]
