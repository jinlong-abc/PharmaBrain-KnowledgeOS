"""
Neo4j 批量导入脚本。

将 gold/kg/csv/ 目录下的节点/边 CSV 文件导入 Neo4j 数据库。

用法：
  # 仅打印命令（不执行，默认）
  python -m gold.kg.run_import

  # 打印 + 执行（直接在本机运行 neo4j-admin）
  python -m gold.kg.run_import --run

  # 在 Docker 容器内执行
  python -m gold.kg.run_import --run --docker pharmabrain-kg

  # 指定数据库名（默认 neo4j）
  python -m gold.kg.run_import --db pharmabrain --run

  # 使用自定义 neo4j-admin 路径
  python -m gold.kg.run_import --neo4j-admin /path/to/neo4j-admin --run

前提：
  - Neo4j 必须已停止（import full 需要离线数据库）
  - Docker 模式：neo4j-admin 在容器内执行，CSV 路径需可访问
  - 已运行 python -m gold.kg.run_export 生成全部 CSV

注意：
  - neo4j-admin database import full 是幂等的（--overwrite-destination 覆盖已有数据库）
  - covalently_targets.csv 为空文件，自动跳过

建库后索引创建：
  python -m gold.kg.run_import --post-index
"""
import argparse
import subprocess
import sys
from pathlib import Path

from config.settings import GOLD_KG_CSV_DIR
from core.logger import get_logger

log = get_logger("gold.kg.import")

# ── 节点文件（顺序不影响导入，标签由 :LABEL 列决定）──────────────────────
NODE_FILES = [
    "proteins.csv",
    "genes.csv",
    "compounds.csv",
    "diseases.csv",
    "go_terms.csv",
    "pathways.csv",
    "subcellular_locations.csv",
    "ec_numbers.csv",
    "variants.csv",
    "side_effects.csv",
    "pdb_entries.csv",
    "clinical_trials.csv",
    "cell_lines.csv",
    "antibodies.csv",
    "adcs.csv",
    "amps.csv",
    "germline_genes.csv",
]

# ── 边文件（空文件自动跳过）───────────────────────────────────────────────
EDGE_FILES = [
    # 蛋白质核心
    "annotated_with.csv",
    "participates_in_reactome.csv",
    "participates_in_kegg.csv",
    "located_in.csv",
    "has_ec.csv",
    "has_structure_protein.csv",
    "interacts_with_ppi.csv",
    # 基因层
    "encodes.csv",
    # 化合物-靶点
    "targets_chembl.csv",
    "targets_bindingdb.csv",
    "targets_drugbank.csv",
    "covalently_targets.csv",       # 当前为空（inchikey全NULL），保留占位
    "degrades_protacdb.csv",
    "metabolized_by.csv",
    "transported_by.csv",
    "interacts_with_ddi.csv",
    # 适应症/副作用/临床
    "has_indication_chembl.csv",
    "has_indication_drugbank.csv",
    "has_side_effect.csv",
    "tested_in.csv",
    "studies.csv",
    # 本体层级
    "is_a_disease.csv",
    "is_a_goterm.csv",
    "is_a_pathway.csv",
    # 变异-疾病
    "associated_with_gwas.csv",
    "causes.csv",
    # 基因-疾病
    "associated_with_ot.csv",
    # 功能基因组
    "has_dependency.csv",
    # 抗体模态
    "targets_antibody.csv",
    "uses_germline.csv",
    "has_structure_antibody.csv",
    # 抗菌肽
    "encoded_by.csv",
]

# ── 建库后的 Cypher 索引/约束（在 Neo4j Browser 或 cypher-shell 执行）──────
POST_IMPORT_CYPHER = """
// ── 唯一性约束（同时创建索引）──────────────────────────────────────────
CREATE CONSTRAINT protein_pk   IF NOT EXISTS FOR (n:Protein)          REQUIRE n.uniprot_id        IS UNIQUE;
CREATE CONSTRAINT gene_pk      IF NOT EXISTS FOR (n:Gene)             REQUIRE n.ensembl_gene_id   IS UNIQUE;
CREATE CONSTRAINT compound_pk  IF NOT EXISTS FOR (n:Compound)         REQUIRE n.standard_inchi_key IS UNIQUE;
CREATE CONSTRAINT disease_pk   IF NOT EXISTS FOR (n:Disease)          REQUIRE n.term_id           IS UNIQUE;
CREATE CONSTRAINT goterm_pk    IF NOT EXISTS FOR (n:GOTerm)           REQUIRE n.go_id             IS UNIQUE;
CREATE CONSTRAINT pathway_pk   IF NOT EXISTS FOR (n:Pathway)          REQUIRE n.pathway_id        IS UNIQUE;
CREATE CONSTRAINT variant_pk   IF NOT EXISTS FOR (n:Variant)          REQUIRE n.variant_id        IS UNIQUE;
CREATE CONSTRAINT pdb_pk       IF NOT EXISTS FOR (n:PDBEntry)         REQUIRE n.pdb_id            IS UNIQUE;
CREATE CONSTRAINT trial_pk     IF NOT EXISTS FOR (n:ClinicalTrial)    REQUIRE n.nct_id            IS UNIQUE;
CREATE CONSTRAINT cellline_pk  IF NOT EXISTS FOR (n:CellLine)         REQUIRE n.depmap_id         IS UNIQUE;
CREATE CONSTRAINT antibody_pk  IF NOT EXISTS FOR (n:Antibody)         REQUIRE n.antibody_id       IS UNIQUE;
CREATE CONSTRAINT adc_pk       IF NOT EXISTS FOR (n:ADC)              REQUIRE n.adc_id            IS UNIQUE;
CREATE CONSTRAINT amp_pk       IF NOT EXISTS FOR (n:AMP)              REQUIRE n.dramp_id          IS UNIQUE;
CREATE CONSTRAINT germline_pk  IF NOT EXISTS FOR (n:GermlineGene)     REQUIRE n.allele            IS UNIQUE;

// ── 高频查询辅助索引 ──────────────────────────────────────────────────
CREATE INDEX protein_gene_name  IF NOT EXISTS FOR (n:Protein)  ON (n.gene_name);
CREATE INDEX protein_organism   IF NOT EXISTS FOR (n:Protein)  ON (n.organism);
CREATE INDEX protein_tier       IF NOT EXISTS FOR (n:Protein)  ON (n.tier);
CREATE INDEX compound_chembl_id IF NOT EXISTS FOR (n:Compound) ON (n.chembl_id);
CREATE INDEX compound_max_phase IF NOT EXISTS FOR (n:Compound) ON (n.max_phase);
CREATE INDEX disease_name       IF NOT EXISTS FOR (n:Disease)  ON (n.name);
CREATE INDEX gene_symbol        IF NOT EXISTS FOR (n:Gene)     ON (n.hgnc_symbol);
CREATE INDEX trial_status       IF NOT EXISTS FOR (n:ClinicalTrial) ON (n.status);
"""


def build_command(
    db: str,
    csv_base: Path,
    neo4j_admin: str = "neo4j-admin",
    overwrite: bool = True,
    csv_root_in_cmd: Path | None = None,
) -> list[str]:
    """构建 neo4j-admin database import full 命令列表。

    csv_root_in_cmd: 命令中使用的 CSV 根路径（Docker 模式下为容器内挂载路径，
                     如 /csv）。文件存在性检查仍用宿主机 csv_base。
    """
    nodes_dir = csv_base / "nodes"
    edges_dir = csv_base / "edges"
    cmd_base = csv_root_in_cmd if csv_root_in_cmd else csv_base
    cmd_nodes_dir = cmd_base / "nodes"
    cmd_edges_dir = cmd_base / "edges"

    # Neo4j 5: database name is a positional argument at the end, not --database=
    flags = [
        "--verbose",
        "--skip-bad-relationships=true",   # 跳过引用不存在节点的边（如 obsolete GO terms）
        "--bad-tolerance=9999999",         # 允许大量坏边（obsolete GO/Reactome disease pathways）
    ]
    if overwrite:
        flags.append("--overwrite-destination=true")

    # 节点文件
    for fname in NODE_FILES:
        p = nodes_dir / fname
        if p.exists() and p.stat().st_size > 10:   # 跳过空文件（仅表头）
            flags.append(f"--nodes={cmd_nodes_dir / fname}")

    # 边文件（空文件跳过）
    for fname in EDGE_FILES:
        p = edges_dir / fname
        if p.exists() and p.stat().st_size > 10:
            flags.append(f"--relationships={cmd_edges_dir / fname}")

    # Neo4j 5: database name is positional (last argument)
    cmd = [neo4j_admin, "database", "import", "full"] + flags + [db]
    return cmd


def run_in_docker(container: str, cmd: list[str]) -> int:
    """将命令转为 docker exec 并执行（容器必须正在运行）。"""
    docker_cmd = ["docker", "exec", container] + cmd
    log.info(f"Docker exec: {' '.join(docker_cmd[:6])} ...")
    return subprocess.call(docker_cmd)


def run_with_docker_image(
    image: str,
    data_dir: Path,
    csv_dir: Path,
    cmd: list[str],
) -> int:
    """用 docker run --rm 运行 neo4j-admin（无需预先启动容器）。

    cmd 中的路径应已替换为容器内路径（/csv/...）。
    data_dir: 宿主机 Neo4j 数据目录，挂载到容器 /data。
    csv_dir:  宿主机 CSV 根目录，挂载到容器 /csv。
    """
    docker_cmd = [
        "docker", "run", "--rm",
        "--entrypoint", "",          # 覆盖默认 entrypoint，直接运行 neo4j-admin
        "-v", f"{data_dir}:/data",
        "-v", f"{csv_dir}:/csv",
        image,
    ] + cmd
    log.info(f"Docker run: docker run --rm {image} {cmd[0]} ...")
    return subprocess.call(docker_cmd)


def print_command(cmd: list[str]):
    """格式化打印 import 命令（方便复制）。"""
    print("\n" + "=" * 70)
    print("neo4j-admin import 命令：")
    print("=" * 70)
    print(cmd[0], cmd[1], cmd[2], cmd[3], "\\")
    for arg in cmd[4:]:
        print(f"  {arg} \\")
    print()


def main():
    parser = argparse.ArgumentParser(description="Neo4j KG 批量导入")
    parser.add_argument("--db", default="neo4j", help="目标数据库名（默认 neo4j）")
    parser.add_argument("--run", action="store_true", help="执行导入（默认仅打印命令）")
    parser.add_argument("--docker", default="", help="Docker 容器名，用 docker exec 执行（容器需在运行）")
    parser.add_argument(
        "--docker-image",
        default="neo4j:5.18-community",
        help="Docker 镜像名，用 docker run --rm 执行（推荐，无需预启动容器）",
    )
    parser.add_argument(
        "--data-dir",
        default="",
        help="宿主机 Neo4j 数据目录（--docker-image 模式用，默认 data/neo4j/）",
    )
    parser.add_argument("--neo4j-admin", default="neo4j-admin", help="neo4j-admin 可执行路径（本机模式）")
    parser.add_argument("--post-index", action="store_true", help="打印建库后的 Cypher 索引语句")
    parser.add_argument("--no-overwrite", action="store_true", help="不覆盖已有数据库")
    parser.add_argument(
        "--csv-root", default="", help="容器内 CSV 挂载路径（Docker 模式），如 /csv"
    )
    args = parser.parse_args()

    if args.post_index:
        print(POST_IMPORT_CYPHER)
        return

    csv_root_in_cmd = Path(args.csv_root) if args.csv_root else None
    cmd = build_command(
        db=args.db,
        csv_base=GOLD_KG_CSV_DIR,
        neo4j_admin=args.neo4j_admin,
        overwrite=not args.no_overwrite,
        csv_root_in_cmd=csv_root_in_cmd,
    )

    node_count = sum(1 for a in cmd if "--nodes=" in a)
    edge_count = sum(1 for a in cmd if "--relationships=" in a)
    log.info(f"导入计划：{node_count} 个节点文件，{edge_count} 个边文件")

    print_command(cmd)

    if not args.run:
        log.info("仅打印命令，未执行。添加 --run 参数执行导入。")
        log.info("提示：Neo4j 必须处于停止状态才能执行 import full")
        return

    log.info("▶ 开始导入...")
    if args.docker:
        # docker exec 模式：容器必须正在运行（neo4j 服务需已停止）
        rc = run_in_docker(args.docker, cmd)
    elif args.csv_root:
        # docker run --rm 模式：用临时容器跑 neo4j-admin
        host_data = Path(args.data_dir) if args.data_dir else Path("data/neo4j")
        if not host_data.is_absolute():
            host_data = Path.cwd() / host_data
        rc = run_with_docker_image(
            image=args.docker_image,
            data_dir=host_data,
            csv_dir=GOLD_KG_CSV_DIR,
            cmd=cmd,
        )
    else:
        rc = subprocess.call(cmd)

    if rc == 0:
        log.info("✓ 导入完成")
        log.info("后续步骤：")
        log.info("  1. 启动 Neo4j")
        log.info("  2. 执行索引：python -m gold.kg.run_import --post-index")
        log.info("     （复制输出的 Cypher 到 Neo4j Browser 执行）")
        log.info("  3. 补充 Open Targets USES_DRUG 边（在线补丁，需 Neo4j 已启动）：")
        log.info("     python -m gold.kg.import_ot_known_drug")
        log.info("     说明：此边不在 CSV pipeline 中，重建后必须手动补跑，否则")
        log.info("     (ClinicalTrial)-[:USES_DRUG]->(Compound) 关系将缺失。")
    else:
        log.error(f"✗ 导入失败，退出码 {rc}")
        sys.exit(rc)


if __name__ == "__main__":
    main()
