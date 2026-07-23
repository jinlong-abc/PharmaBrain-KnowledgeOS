"""
Protein 节点导出器。

来源：uniprot.db（主）+ string.db（string_annotation）+ dramp.db（:AMP 标签）
输出：csv/nodes/proteins.csv

节点设计参考：after_silver/按节点整理分析/01_Protein节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


# DRAMP 有 UniProt 对应的 dramp_id 集合（用于打 :AMP 标签）
_AMP_UNIPROT_SQL = """
    SELECT DISTINCT uniprot
    FROM dramp_sequences
    WHERE uniprot IS NOT NULL AND uniprot != ''
"""

# STRING annotation 映射（string_id → annotation）
_STRING_ANNO_SQL = """
    SELECT string_id, annotation
    FROM proteins
    WHERE annotation IS NOT NULL
"""

# UniProt 主查询：拼接 function_text / subunit_text / tissue_specificity / ptm_text
_UNIPROT_SQL = """
    SELECT
        p.accession                                     AS uniprot_id,
        p.gene_name,
        p.protein_name,
        p.organism,
        p.seq_length,
        p.mass_dalton,
        p.ec_number,
        -- 功能描述
        MAX(CASE WHEN a.type = 'FUNCTION'           THEN a.value END) AS function_text,
        MAX(CASE WHEN a.type = 'SUBUNIT'            THEN a.value END) AS subunit_text,
        MAX(CASE WHEN a.type = 'TISSUE SPECIFICITY' THEN a.value END) AS tissue_specificity,
        MAX(CASE WHEN a.type = 'PTM'                THEN a.value END) AS ptm_text,
        -- 跨库 ID（xrefs.external_id 为实际列名）
        MAX(CASE WHEN x.db_name = 'Ensembl'  THEN x.external_id END) AS ensembl_gene_id,
        MAX(CASE WHEN x.db_name = 'GeneID'   THEN x.external_id END) AS entrez_id,
        MAX(CASE WHEN x.db_name = 'STRING'   THEN x.external_id END) AS string_id
    FROM proteins p
    LEFT JOIN annotations a ON p.accession = a.accession
    LEFT JOIN xrefs       x ON p.accession = x.accession
    WHERE p.entry_type = 'UniProtKB reviewed (Swiss-Prot)'
      AND p.organism IS NOT NULL
    GROUP BY p.accession
"""


class ProteinExporter(BaseNodeExporter):
    node_label = "Protein"
    output_file = "proteins.csv"
    silver_db = "uniprot"

    def header(self) -> list[str]:
        return [
            ":ID(Protein)",
            "uniprot_id",
            "gene_name",
            "protein_name",
            "organism",
            "seq_length:int",
            "mass_dalton:int",
            "ec_number",
            "function_text",
            "subunit_text",
            "tissue_specificity",
            "ptm_text",
            "string_annotation",
            "ensembl_gene_id",
            "entrez_id",
            "string_id",
            "tier:int",
            ":LABEL",
        ]

    def _load_amp_uniprots(self) -> set[str]:
        try:
            cur = self.db("dramp").execute(_AMP_UNIPROT_SQL)
            return {row["uniprot"] for row in cur.fetchall()}
        except Exception:
            self.log.warning("dramp.db 读取失败，跳过 :AMP 标签")
            return set()

    def _load_string_annotations(self) -> dict[str, str]:
        try:
            cur = self.db("string").execute(_STRING_ANNO_SQL)
            return {row["string_id"]: row["annotation"] for row in cur.fetchall()}
        except Exception:
            self.log.warning("string.db 读取失败，跳过 string_annotation")
            return {}

    def _tier(self, organism: str) -> int:
        if organism is None:
            return 1
        org = organism.lower()
        if "homo sapiens" in org:
            return 1
        if "mus musculus" in org or "rattus norvegicus" in org:
            return 2
        return 3

    def rows(self) -> Iterator[list]:
        amp_uniprots = self._load_amp_uniprots()
        string_annos = self._load_string_annotations()

        cur = self.db("uniprot").execute(_UNIPROT_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                uid = r["uniprot_id"]
                organism = r["organism"] or ""
                tier = self._tier(organism)

                # 多标签：Protein 基础 + AMP（如果在 DRAMP 中）
                labels = "Protein;AMP" if uid in amp_uniprots else "Protein"

                # string_annotation：通过 string_id 匹配
                string_id = r["string_id"]
                string_anno = string_annos.get(string_id, "") if string_id else ""

                yield [
                    uid,                        # :ID
                    uid,                        # uniprot_id
                    r["gene_name"] or "",
                    r["protein_name"] or "",
                    organism,
                    r["seq_length"] or "",
                    r["mass_dalton"] or "",
                    r["ec_number"] or "",
                    r["function_text"] or "",
                    r["subunit_text"] or "",
                    r["tissue_specificity"] or "",
                    r["ptm_text"] or "",
                    string_anno,
                    r["ensembl_gene_id"] or "",
                    r["entrez_id"] or "",
                    string_id or "",
                    tier,
                    labels,
                ]
