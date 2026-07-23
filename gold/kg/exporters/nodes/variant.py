"""
Variant 节点导出器。

来源：clinvar.db（variants + variant_conditions）+ gwas.db（associations）
输出：csv/nodes/variants.csv

节点设计参考：after_silver/按节点整理分析/09_Variant节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


# ClinVar：取 Pathogenic / Likely pathogenic 的变异，按 variation_id 去重取最严重
_CLINVAR_SQL = """
    SELECT
        v.variation_id,
        v.name          AS variant_name,
        v.variant_type,
        v.gene_symbol,
        v.ncbi_gene_id,
        v.rs_id,
        v.chromosome,
        v.pos_start,
        v.ref_allele,
        v.alt_allele,
        v.review_status,
        vc.clinical_significance
    FROM variants v
    JOIN variant_conditions vc ON v.variation_id = vc.variation_id
    WHERE vc.clinical_significance IN ('Pathogenic', 'Likely pathogenic')
"""

# GWAS：全基因组显著性阈值
_GWAS_SQL = """
    SELECT
        assoc_id,
        rsid,
        chr_id,
        chr_pos,
        p_value
    FROM associations
    WHERE p_value < 5e-8
"""

# ClinVar 临床意义严重性排序（数值越大越严重）
_CLINSIG_RANK = {
    "Pathogenic": 2,
    "Likely pathogenic": 1,
}


class VariantExporter(BaseNodeExporter):
    node_label = "Variant"
    output_file = "variants.csv"
    silver_db = "clinvar"

    def header(self) -> list[str]:
        return [
            ":ID(Variant)",
            "variant_id",
            "source_db",
            "rsid",
            "gene_symbol",
            "ncbi_gene_id",
            "chromosome",
            "position:int",
            "ref_allele",
            "alt_allele",
            "clinical_significance",
            "review_status",
            ":LABEL",
        ]

    def _clinvar_rows(self) -> Iterator[list]:
        cur = self.db("clinvar").execute(_CLINVAR_SQL)
        # Deduplicate by variation_id, keeping most severe clinical_significance
        best: dict[int, dict] = {}
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                vid = r["variation_id"]
                rank = _CLINSIG_RANK.get(r["clinical_significance"] or "", 0)
                if vid not in best or rank > _CLINSIG_RANK.get(
                    best[vid]["clinical_significance"] or "", 0
                ):
                    best[vid] = dict(r)

        for vid, r in best.items():
            node_id = f"ClinVar:{vid}"
            pos = r["pos_start"]
            yield [
                node_id,
                node_id,
                "ClinVar",
                r["rs_id"] or "",
                r["gene_symbol"] or "",
                r["ncbi_gene_id"] or "",
                r["chromosome"] or "",
                pos if pos is not None else "",
                r["ref_allele"] or "",
                r["alt_allele"] or "",
                r["clinical_significance"] or "",
                r["review_status"] or "",
                "Variant",
            ]

    def _gwas_rows(self) -> Iterator[list]:
        cur = self.db("gwas").execute(_GWAS_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                node_id = f"GWAS:{r['assoc_id']}"
                pos = r["chr_pos"]
                yield [
                    node_id,
                    r["rsid"] or "",
                    "GWAS",
                    r["rsid"] or "",
                    r["chr_id"] or "",
                    pos if pos is not None else "",
                    "",     # ref_allele not available
                    "",     # alt_allele not available
                    "",     # clinical_significance not applicable
                    "",     # review_status not applicable
                    "Variant",
                ]

    def rows(self) -> Iterator[list]:
        yield from self._clinvar_rows()
        yield from self._gwas_rows()
