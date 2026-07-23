"""
ADC 节点导出器。

来源：adcdb.db — adcs 表，关联 antibodies/payloads 表获取名称
输出：csv/nodes/adcs.csv

节点设计参考：after_silver/按节点整理分析/15_ADC节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


# Join antibodies and payloads tables for human-readable names
# Both foreign keys may be NULL; use LEFT JOIN
_SQL = """
    SELECT
        a.adc_id,
        a.adc_name,
        a.drug_status,
        a.dar,
        a.approval_info,
        a.drugbank_id,
        a.organizations,
        a.antibody_id,
        a.payload_id,
        ab.inn_name   AS antibody_name_text,
        pay.name      AS payload_name_text
    FROM adcs a
    LEFT JOIN antibodies ab  ON a.antibody_id = ab.id
    LEFT JOIN payloads   pay ON a.payload_id  = pay.id
    WHERE a.drug_status != 'Investigative'
      AND a.drug_status IS NOT NULL
"""

# Fallback SQL without JOINs (in case antibodies/payloads tables don't exist)
_SQL_SIMPLE = """
    SELECT
        adc_id,
        adc_name,
        drug_status,
        dar,
        approval_info,
        drugbank_id,
        organizations,
        antibody_id,
        payload_id
    FROM adcs
    WHERE drug_status != 'Investigative'
      AND drug_status IS NOT NULL
"""


class ADCExporter(BaseNodeExporter):
    node_label = "ADC"
    output_file = "adcs.csv"
    silver_db = "adcdb"

    def header(self) -> list[str]:
        return [
            ":ID(ADC)",
            "adc_id",
            "name",
            "drug_status",
            "dar:float",
            "approval_info",
            "drugbank_id",
            "antibody_name_text",
            "payload_name_text",
            "organizations",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        conn = self.db("adcdb")
        # Try the JOIN query first; fall back to simple if schema differs
        try:
            cur = conn.execute(_SQL)
            use_join = True
        except Exception:
            self.log.warning("adcdb JOIN 查询失败，降级到简单查询（无抗体/载荷名称）")
            cur = conn.execute(_SQL_SIMPLE)
            use_join = False

        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                dar = r["dar"]
                if use_join:
                    ab_name = r["antibody_name_text"] or ""
                    pay_name = r["payload_name_text"] or ""
                else:
                    ab_name = ""
                    pay_name = ""
                yield [
                    r["adc_id"],        # :ID
                    r["adc_id"],
                    r["adc_name"] or "",
                    r["drug_status"] or "",
                    dar if dar is not None else "",
                    r["approval_info"] or "",
                    r["drugbank_id"] or "",
                    ab_name,
                    pay_name,
                    r["organizations"] or "",
                    "ADC",
                ]
