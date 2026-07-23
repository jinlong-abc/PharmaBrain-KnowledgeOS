"""
ClinicalTrial 节点导出器。

来源：clinicaltrials.db — studies 表
输出：csv/nodes/clinical_trials.csv

节点设计参考：after_silver/按节点整理分析/12_ClinicalTrial节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT nct_id, brief_title, overall_status, phase,
           study_type, enrollment, start_date, completion_date,
           COALESCE(source, 'ClinicalTrials.gov') AS source
    FROM studies
"""


class ClinicalTrialExporter(BaseNodeExporter):
    node_label = "ClinicalTrial"
    output_file = "clinical_trials.csv"
    silver_db = "clinicaltrials"

    def header(self) -> list[str]:
        return [
            ":ID(ClinicalTrial)",
            "nct_id",
            "title",
            "phase",
            "status",
            "start_date",
            "enrollment:int",
            "source",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("clinicaltrials").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                enrollment = r["enrollment"]
                yield [
                    r["nct_id"],        # :ID
                    r["nct_id"],
                    r["brief_title"] or "",
                    r["phase"] or "",
                    r["overall_status"] or "",
                    r["start_date"] or "",
                    enrollment if enrollment is not None else "",
                    r["source"] or "ClinicalTrials.gov",
                    "ClinicalTrial",
                ]
