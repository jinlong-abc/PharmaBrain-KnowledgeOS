"""
Open Targets known_drug 增量导入脚本。

从 data/raw/opentargets/2026_03/known_drug/ 读取数据，对运行中的 Neo4j 执行：

  1. 给 Compound 节点补充 pref_name 字段（药物首选名）
  2. 新建边 (ClinicalTrial)-[:USES_DRUG {phase, status}]->(Compound)

用法：
  python -m gold.kg.import_ot_known_drug [--dry-run] [--batch-size 500]

说明：
  - 脚本使用在线 Bolt 连接，无需停止 Neo4j
  - 只更新/创建已存在的节点，不新建 ClinicalTrial 或 Compound 节点
  - 幂等：重复运行不会产生重复边（使用 MERGE）
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
from neo4j import GraphDatabase

# ── 路径与配置 ──────────────────────────────────────────────────────────────

ROOT = Path(__file__).parent.parent.parent          # 奖章架构尝试/
DATA_DIR = ROOT / "data/raw/opentargets/2026_03/known_drug"

NEO4J_URI      = "bolt://localhost:7687"
NEO4J_USER     = "neo4j"
NEO4J_PASSWORD = "pharma2026"

DEFAULT_BATCH = 500


# ── 数据加载与清洗 ──────────────────────────────────────────────────────────

def load_known_drug() -> pd.DataFrame:
    print(f"读取 {DATA_DIR} ...")
    df = pd.read_parquet(DATA_DIR)
    print(f"  原始行数: {len(df):,}")

    # 提取 NCT 编号（urls 字段是 numpy array of dict）
    def extract_nct(urls) -> list[str]:
        ncts = []
        for u in urls:
            if isinstance(u, dict):
                m = re.search(r"(NCT\d+)", u.get("url", ""))
                if m:
                    ncts.append(m.group(1))
        return ncts

    df["nct_ids"] = df["urls"].apply(extract_nct)

    # 只保留有 NCT 编号和 chembl_id 的行
    df = df[df["nct_ids"].map(len) > 0].copy()
    df = df[df["drugId"].notna() & df["drugId"].str.startswith("CHEMBL")]
    print(f"  过滤后（含NCT）: {len(df):,} 行")

    # 展开 nct_ids → 每行一个 (nct_id, chembl_id)
    df = df.explode("nct_ids").rename(columns={"nct_ids": "nct_id"})
    df = df[df["nct_id"].notna()].copy()

    # 标准化 phase/status
    df["phase"] = pd.to_numeric(df["phase"], errors="coerce")
    df["status"] = df["status"].fillna("").astype(str).str.strip()

    print(f"  展开后行数: {len(df):,}")
    print(f"  唯一 NCT 编号: {df['nct_id'].nunique():,}")
    print(f"  唯一 ChEMBL ID: {df['drugId'].nunique():,}")
    return df


# ── Neo4j 操作 ──────────────────────────────────────────────────────────────

def update_compound_names(session, records: list[dict], dry_run: bool):
    """给 Compound 节点补充 pref_name。"""
    if dry_run:
        print(f"  [dry-run] 将更新 {len(records)} 个 Compound 节点的 pref_name")
        return 0

    query = """
    UNWIND $rows AS row
    MATCH (c:Compound {chembl_id: row.chembl_id})
    WHERE c.pref_name IS NULL OR c.pref_name = ''
    SET c.pref_name = row.pref_name
    RETURN count(*) AS updated
    """
    result = session.run(query, rows=records)
    return result.single()["updated"]


def create_uses_drug_edges(session, records: list[dict], dry_run: bool):
    """创建 (ClinicalTrial)-[:USES_DRUG]->(Compound) 边。"""
    if dry_run:
        print(f"  [dry-run] 将创建/合并 {len(records)} 条 USES_DRUG 边")
        return 0

    query = """
    UNWIND $rows AS row
    MATCH (ct:ClinicalTrial {nct_id: row.nct_id})
    MATCH (c:Compound {chembl_id: row.chembl_id})
    MERGE (ct)-[r:USES_DRUG]->(c)
    ON CREATE SET r.phase = row.phase, r.status = row.status
    RETURN count(*) AS merged
    """
    result = session.run(query, rows=records)
    return result.single()["merged"]


def run_in_batches(session, records: list[dict], fn, batch_size: int, dry_run: bool) -> int:
    total = 0
    for i in range(0, len(records), batch_size):
        batch = records[i: i + batch_size]
        total += fn(session, batch, dry_run)
        if not dry_run:
            pct = min(i + batch_size, len(records))
            print(f"  进度: {pct:,}/{len(records):,}", end="\r")
    if not dry_run:
        print()
    return total


# ── 主流程 ──────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Open Targets known_drug 增量导入")
    parser.add_argument("--dry-run", action="store_true", help="只统计，不写入数据库")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH, help="每批写入条数")
    args = parser.parse_args()

    df = load_known_drug()

    # ── 1. pref_name 更新记录（每个 chembl_id 取一条）─────────────────────
    name_records = (
        df[["drugId", "prefName"]]
        .drop_duplicates("drugId")
        .rename(columns={"drugId": "chembl_id", "prefName": "pref_name"})
        .dropna(subset=["pref_name"])
        .to_dict("records")
    )
    print(f"\n待更新 pref_name 的 Compound: {len(name_records):,}")

    # ── 2. USES_DRUG 边记录（nct_id × chembl_id 唯一组合）────────────────
    edge_records = (
        df[["nct_id", "drugId", "phase", "status"]]
        .drop_duplicates(["nct_id", "drugId"])
        .rename(columns={"drugId": "chembl_id"})
        .to_dict("records")
    )
    print(f"待创建 USES_DRUG 边: {len(edge_records):,}")

    if args.dry_run:
        print("\n[dry-run 模式，不连接数据库]")
        update_compound_names(None, name_records, dry_run=True)
        create_uses_drug_edges(None, edge_records, dry_run=True)
        return

    # ── 连接 Neo4j ─────────────────────────────────────────────────────────
    print(f"\n连接 Neo4j: {NEO4J_URI} ...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        with driver.session() as session:

            # Step 1: 更新 pref_name
            print("\n[Step 1] 更新 Compound.pref_name ...")
            updated = run_in_batches(session, name_records,
                                     update_compound_names, args.batch_size, False)
            print(f"  实际更新（原为空）: {updated:,} 个节点")

            # Step 2: 创建 USES_DRUG 边
            print("\n[Step 2] 创建 (ClinicalTrial)-[:USES_DRUG]->(Compound) 边 ...")
            merged = run_in_batches(session, edge_records,
                                    create_uses_drug_edges, args.batch_size, False)
            print(f"  新建边: {merged:,} 条")

            # Step 3: 建索引（如不存在）
            print("\n[Step 3] 确保索引存在 ...")
            session.run(
                "CREATE INDEX compound_pref_name IF NOT EXISTS "
                "FOR (n:Compound) ON (n.pref_name)"
            )
            print("  索引 compound_pref_name: OK")

    finally:
        driver.close()

    print("\n✓ 导入完成")


if __name__ == "__main__":
    main()
