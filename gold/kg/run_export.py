"""
Gold KG 导出主入口：从28个银层 SQLite → Neo4j CSV 批量导入文件。

用法：
  python -m gold.kg.run_export                  # 全量导出（已存在的跳过）
  python -m gold.kg.run_export --force          # 强制重建所有 CSV
  python -m gold.kg.run_export --only nodes     # 只导出节点
  python -m gold.kg.run_export --only edges     # 只导出边
  python -m gold.kg.run_export --target Protein # 只导出指定节点/边

输出目录：gold/kg/csv/nodes/ 和 gold/kg/csv/edges/
后续步骤：python -m gold.kg.run_import（触发 neo4j-admin database import）
"""
import argparse
import time

from core.logger import get_logger

# ── 节点导出器注册表（按构建顺序，依赖少的在前）──────────────────────────
from gold.kg.exporters.nodes.protein import ProteinExporter
from gold.kg.exporters.nodes.gene import GeneExporter
from gold.kg.exporters.nodes.compound import CompoundExporter
from gold.kg.exporters.nodes.disease import DiseaseExporter
from gold.kg.exporters.nodes.go_term import GOTermExporter
from gold.kg.exporters.nodes.pathway import PathwayExporter
from gold.kg.exporters.nodes.subcellular_location import SubcellularLocationExporter
from gold.kg.exporters.nodes.ec_number import ECNumberExporter
from gold.kg.exporters.nodes.variant import VariantExporter
from gold.kg.exporters.nodes.side_effect import SideEffectExporter
from gold.kg.exporters.nodes.pdb_entry import PDBEntryExporter
from gold.kg.exporters.nodes.clinical_trial import ClinicalTrialExporter
from gold.kg.exporters.nodes.cell_line import CellLineExporter
from gold.kg.exporters.nodes.antibody import AntibodyExporter
from gold.kg.exporters.nodes.adc import ADCExporter
from gold.kg.exporters.nodes.amp import AMPExporter
from gold.kg.exporters.nodes.germline_gene import GermlineGeneExporter

NODE_EXPORTERS = [
    ProteinExporter,
    GeneExporter,
    CompoundExporter,
    DiseaseExporter,
    GOTermExporter,
    PathwayExporter,
    SubcellularLocationExporter,
    ECNumberExporter,
    VariantExporter,
    SideEffectExporter,
    PDBEntryExporter,
    ClinicalTrialExporter,
    CellLineExporter,
    AntibodyExporter,
    ADCExporter,
    AMPExporter,
    GermlineGeneExporter,
]

# ── 边导出器注册表（节点全部导出后再跑边）────────────────────────────────
from gold.kg.exporters.edges.annotated_with import AnnotatedWithExporter
from gold.kg.exporters.edges.participates_in_reactome import ParticipatesInReactomeExporter
from gold.kg.exporters.edges.participates_in_kegg import ParticipatesInKEGGExporter
from gold.kg.exporters.edges.located_in import LocatedInExporter
from gold.kg.exporters.edges.has_ec import HasECExporter
from gold.kg.exporters.edges.has_structure_protein import HasStructureProteinExporter
from gold.kg.exporters.edges.encodes import EncodesExporter
from gold.kg.exporters.edges.interacts_with_ppi import InteractsWithPPIExporter
from gold.kg.exporters.edges.targets_chembl import TargetsChEMBLExporter
from gold.kg.exporters.edges.targets_bindingdb import TargetsBindingDBExporter
from gold.kg.exporters.edges.targets_drugbank import TargetsDrugBankExporter
from gold.kg.exporters.edges.has_indication_chembl import HasIndicationChEMBLExporter
from gold.kg.exporters.edges.has_indication_drugbank import HasIndicationDrugBankExporter
from gold.kg.exporters.edges.has_side_effect import HasSideEffectExporter
from gold.kg.exporters.edges.tested_in import TestedInExporter
from gold.kg.exporters.edges.covalently_targets import CovalentlyTargetsExporter
from gold.kg.exporters.edges.is_a_disease import IsADiseaseExporter
from gold.kg.exporters.edges.is_a_goterm import IsAGOTermExporter
from gold.kg.exporters.edges.is_a_pathway import IsAPathwayExporter
from gold.kg.exporters.edges.associated_with_gwas import AssociatedWithGWASExporter
from gold.kg.exporters.edges.causes import CausesExporter
from gold.kg.exporters.edges.associated_with_ot import AssociatedWithOTExporter
from gold.kg.exporters.edges.has_dependency import HasDependencyExporter
from gold.kg.exporters.edges.targets_antibody import TargetsAntibodyExporter
from gold.kg.exporters.edges.uses_germline import UsesGermlineExporter
from gold.kg.exporters.edges.has_structure_antibody import HasStructureAntibodyExporter
from gold.kg.exporters.edges.degrades import DegradesPROTACExporter
from gold.kg.exporters.edges.encoded_by import EncodedByExporter
from gold.kg.exporters.edges.studies import StudiesExporter
from gold.kg.exporters.edges.metabolized_by import MetabolizedByExporter
from gold.kg.exporters.edges.transported_by import TransportedByExporter
from gold.kg.exporters.edges.interacts_with_ddi import InteractsWithDDIExporter

EDGE_EXPORTERS = [
    # ── 注释关系 ──
    AnnotatedWithExporter,          # Protein → GOTerm
    LocatedInExporter,              # Protein → SubcellularLocation
    HasECExporter,                  # Protein → ECNumber
    # ── 结构关系 ──
    HasStructureProteinExporter,    # Protein → PDBEntry
    HasStructureAntibodyExporter,   # Antibody → PDBEntry
    # ── 基因组关系 ──
    EncodesExporter,                # Gene → Protein
    # ── 通路关系 ──
    ParticipatesInReactomeExporter, # Protein → Pathway (Reactome)
    ParticipatesInKEGGExporter,     # Protein → Pathway (KEGG)
    IsAPathwayExporter,             # Pathway → Pathway
    # ── GO 本体 ──
    IsAGOTermExporter,              # GOTerm → GOTerm
    # ── 疾病本体 ──
    IsADiseaseExporter,             # Disease → Disease
    # ── PPI ──
    InteractsWithPPIExporter,       # Protein → Protein (STRING)
    # ── 化合物-蛋白活性 ──
    TargetsChEMBLExporter,          # Compound → Protein (ChEMBL)
    TargetsBindingDBExporter,       # Compound → Protein (BindingDB)
    TargetsDrugBankExporter,        # Compound → Protein (DrugBank)
    CovalentlyTargetsExporter,      # Compound → Protein (CovBinderInPDB)
    DegradesPROTACExporter,         # Compound → Protein (PROTAC-DB)
    MetabolizedByExporter,          # Compound → Protein (DrugBank enzymes)
    TransportedByExporter,          # Compound → Protein (DrugBank transporters)
    # ── 化合物-疾病 ──
    HasIndicationChEMBLExporter,    # Compound → Disease (ChEMBL)
    HasIndicationDrugBankExporter,  # Compound → Disease (DrugBank)
    # ── 化合物-副作用 ──
    HasSideEffectExporter,          # Compound → SideEffect
    # ── 化合物-临床试验 ──
    TestedInExporter,               # Compound → ClinicalTrial
    # ── 化合物-化合物 ──
    InteractsWithDDIExporter,       # Compound → Compound (DDI)
    # ── 变异-疾病 ──
    AssociatedWithGWASExporter,     # Variant → Disease (GWAS)
    CausesExporter,                 # Variant → Disease (ClinVar)
    # ── 基因-疾病 ──
    AssociatedWithOTExporter,       # Gene → Disease (OpenTargets)
    # ── 细胞系依赖 ──
    HasDependencyExporter,          # CellLine → Gene (DepMap)
    # ── 抗体关系 ──
    TargetsAntibodyExporter,        # Antibody → Protein (TheraSAbDab)
    UsesGermlineExporter,           # Antibody → GermlineGene (SAbDab→IMGT)
    # ── AMP 关系 ──
    EncodedByExporter,              # AMP → Protein (DRAMP)
    # ── 临床试验-疾病 ──
    StudiesExporter,                # ClinicalTrial → Disease
]


def main():
    parser = argparse.ArgumentParser(description="Gold KG CSV 导出")
    parser.add_argument("--force", action="store_true", help="强制重建所有 CSV")
    parser.add_argument("--only", choices=["nodes", "edges"], help="只导出节点或边")
    parser.add_argument("--target", help="只导出指定名称（如 Protein / TARGETS）")
    args = parser.parse_args()

    log = get_logger("gold.kg")
    t0 = time.time()
    total = 0

    def should_run(name: str) -> bool:
        if args.target:
            return name.lower() == args.target.lower()
        return True

    # ── 节点 ──
    if args.only != "edges":
        log.info("═══ 节点导出 ═══")
        for ExporterCls in NODE_EXPORTERS:
            exp = ExporterCls(force=args.force)
            if should_run(exp.node_label):
                try:
                    n = exp.run()
                    total += n
                except Exception as e:
                    log.error(f"✗ {exp.node_label} 导出失败：{e}")
                finally:
                    exp.close()

    # ── 边 ──
    if args.only != "nodes":
        log.info("═══ 边导出 ═══")
        for ExporterCls in EDGE_EXPORTERS:
            exp = ExporterCls(force=args.force)
            if should_run(exp.edge_type):
                try:
                    n = exp.run()
                    total += n
                except Exception as e:
                    log.error(f"✗ {exp.edge_type} 导出失败：{e}")
                finally:
                    exp.close()

    log.info(f"═══ 完成，共导出 {total:,} 行，耗时 {time.time() - t0:.1f}s ═══")


if __name__ == "__main__":
    main()
