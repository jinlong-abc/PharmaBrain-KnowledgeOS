"""
WHO ICTRP 银层 Adapter

从 WHO ICTRP 导出的 XML 文件解析临床试验数据，写入 clinicaltrials.db。

数据来源：
  WHO ICTRP Search Portal（https://trialsearch.who.int/）
  Advanced Search → 选 Chinese Clinical Trial Registry → Export to XML

支持的注册库（通过 source_register 字段区分）：
  - ChiCTR（中国临床试验注册中心）
  - EU-CTR（欧盟）
  - ISRCTN（英国）
  - JPRN（日本）
  - 等其他 WHO 初级注册机构

WHO ICTRP XML 字段映射到 clinicaltrials.db studies 表：
  TrialID            → nct_id（原始注册号，如 ChiCTR2000029459）
  public_title       → brief_title
  recruitment_status → overall_status
  phase              → phase
  date_registration  → start_date
  target_size        → enrollment
  source_register    → source（新字段）

运行方式：
  将 WHO ICTRP 导出的 XML 文件放到 data/raw/ictrp/2026_03/ 目录下，
  然后运行：
    python -m adapters.ictrp.silver
"""
from __future__ import annotations

import logging
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

log = logging.getLogger(__name__)

# 状态值标准化（ICTRP → ClinicalTrials.gov 风格）
_STATUS_MAP = {
    "recruiting": "RECRUITING",
    "not yet recruiting": "NOT_YET_RECRUITING",
    "completed": "COMPLETED",
    "terminated": "TERMINATED",
    "withdrawn": "WITHDRAWN",
    "suspended": "SUSPENDED",
    "active, not recruiting": "ACTIVE_NOT_RECRUITING",
    "enrolling by invitation": "RECRUITING",
    "unknown": "UNKNOWN",
}

# 期数标准化（兼容 ClinicalTrials.gov 和 ChiCTR 两种格式）
_PHASE_MAP = {
    # ClinicalTrials.gov 格式
    "phase 0": "EARLY_PHASE1",
    "phase 1": "PHASE1",
    "phase 1-2": "PHASE1/PHASE2",
    "phase 1/2": "PHASE1/PHASE2",
    "phase 2": "PHASE2",
    "phase 2-3": "PHASE2/PHASE3",
    "phase 2/3": "PHASE2/PHASE3",
    "phase 3": "PHASE3",
    "phase 4": "PHASE4",
    # ChiCTR 数字格式
    "1": "PHASE1",
    "2": "PHASE2",
    "3": "PHASE3",
    "4": "PHASE4",
    "1-2": "PHASE1/PHASE2",
    "2-3": "PHASE2/PHASE3",
    "0": "EARLY_PHASE1",
    # ChiCTR 长格式
    "i (phase i study)": "PHASE1",
    "ii (phase ii study)": "PHASE2",
    "iii (phase iii study)": "PHASE3",
    "iv (phase iv study)": "PHASE4",
    "i+ii (phase i+phase ii)": "PHASE1/PHASE2",
    "post-market": "PHASE4",
    "n/a": "NA",
    "not applicable": "NA",
    "": "NA",
}


def _text(el: ET.Element | None) -> str:
    if el is None:
        return ""
    return (el.text or "").strip()


def _norm_status(raw: str) -> str:
    return _STATUS_MAP.get(raw.lower().strip(), raw.upper().replace(" ", "_"))


def _norm_phase(raw: str) -> str:
    return _PHASE_MAP.get(raw.lower().strip(), raw.upper())


def _parse_xml(xml_path: Path) -> list[dict]:
    """解析 WHO ICTRP XML，返回试验字典列表。"""
    log.info(f"解析 {xml_path.name} ...")
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except ET.ParseError as e:
        log.error(f"XML 解析失败：{e}")
        return []

    trials = []
    # ICTRP XML 结构：<trials><trial>...</trial></trials>
    # 或 <export><Trial>...</Trial></export>
    for trial in root.iter("Trial"):
        trial_id   = _text(trial.find("TrialID"))
        if not trial_id:
            trial_id = _text(trial.find("trial_id"))
        if not trial_id:
            continue

        title = (
            _text(trial.find("public_title"))
            or _text(trial.find("Scientific_title"))
            or _text(trial.find("scientific_title"))
            or ""
        )
        status_raw = (
            _text(trial.find("Recruitment_Status"))
            or _text(trial.find("recruitment_status"))
            or _text(trial.find("Recruitment_status"))
            or ""
        )
        phase_raw = (
            _text(trial.find("phase"))
            or _text(trial.find("Phase"))
            or ""
        )
        date_reg = (
            _text(trial.find("date_registration"))
            or _text(trial.find("Date_registration"))
            or ""
        )
        # enrollment / target_size
        enroll_str = (
            _text(trial.find("target_size"))
            or _text(trial.find("Target_size"))
            or _text(trial.find("enrollment"))
            or ""
        )
        try:
            enrollment = int(enroll_str.replace(",", "").strip())
        except ValueError:
            enrollment = None

        source = (
            _text(trial.find("source_register"))
            or _text(trial.find("Source_Register"))
            or "ICTRP"
        )

        # 干预措施（可选，如有）
        # ICTRP XML 字段名为 <Intervention>（单数，大写I）
        interventions_raw = (
            _text(trial.find("Intervention"))
            or _text(trial.find("interventions"))
            or _text(trial.find("Interventions"))
            or ""
        )

        # 适应症（可选）
        condition_raw = (
            _text(trial.find("condition"))
            or _text(trial.find("Condition"))
            or _text(trial.find("health_condition_code"))
            or ""
        )

        trials.append({
            "nct_id": trial_id,
            "brief_title": title[:500] if title else "",
            "overall_status": _norm_status(status_raw),
            "phase": _norm_phase(phase_raw),
            "study_type": "INTERVENTIONAL",
            "enrollment": enrollment,
            "start_date": date_reg[:20] if date_reg else "",
            "source": source,
            "interventions_raw": interventions_raw[:1000] if interventions_raw else "",
            "condition_raw": condition_raw[:500] if condition_raw else "",
        })

    log.info(f"  解析到 {len(trials)} 条试验")
    return trials


def _ensure_source_column(conn: sqlite3.Connection):
    """给 studies 表加 source 列（如不存在）。"""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(studies)").fetchall()]
    if "source" not in cols:
        conn.execute("ALTER TABLE studies ADD COLUMN source TEXT DEFAULT 'ClinicalTrials.gov'")
        conn.execute("UPDATE studies SET source = 'ClinicalTrials.gov' WHERE source IS NULL")
        log.info("已给 studies 表添加 source 列")


def run(xml_dir: Path, db_path: Path, source_filter: str | None = None):
    """
    解析 xml_dir 下所有 .xml 文件，写入 db_path 的 clinicaltrials.db。

    source_filter: 只导入指定来源，如 'ChiCTR'（None 则全部导入）
    """
    xml_files = list(xml_dir.glob("*.xml"))
    if not xml_files:
        log.error(f"在 {xml_dir} 下未找到 .xml 文件")
        return

    log.info(f"找到 {len(xml_files)} 个 XML 文件")

    all_trials = []
    for f in xml_files:
        all_trials.extend(_parse_xml(f))

    if source_filter:
        before = len(all_trials)
        all_trials = [t for t in all_trials
                      if source_filter.lower() in t["source"].lower()]
        log.info(f"按来源过滤 '{source_filter}'：{before} → {len(all_trials)}")

    if not all_trials:
        log.warning("没有可导入的试验数据")
        return

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    _ensure_source_column(conn)

    inserted = updated = skipped = 0
    with conn:
        for t in all_trials:
            existing = conn.execute(
                "SELECT nct_id FROM studies WHERE nct_id = ?", (t["nct_id"],)
            ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE studies SET
                        brief_title    = ?,
                        overall_status = ?,
                        phase          = ?,
                        enrollment     = ?,
                        start_date     = ?,
                        source         = ?
                    WHERE nct_id = ?
                """, (
                    t["brief_title"], t["overall_status"], t["phase"],
                    t["enrollment"], t["start_date"], t["source"],
                    t["nct_id"],
                ))
                updated += 1
            else:
                conn.execute("""
                    INSERT INTO studies
                        (nct_id, brief_title, overall_status, phase,
                         study_type, enrollment, start_date, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    t["nct_id"], t["brief_title"], t["overall_status"],
                    t["phase"], t["study_type"], t["enrollment"],
                    t["start_date"], t["source"],
                ))
                inserted += 1

            # 写入 interventions 表（如有）
            if t["interventions_raw"]:
                for name in t["interventions_raw"].split(";"):
                    name = name.strip()
                    if name:
                        conn.execute("""
                            INSERT OR IGNORE INTO interventions
                                (nct_id, intervention_type, name, name_lower)
                            VALUES (?, 'DRUG', ?, ?)
                        """, (t["nct_id"], name[:200], name[:200].lower()))

    conn.close()
    log.info(f"导入完成：新增 {inserted}，更新 {updated}，跳过 {skipped}")
    log.info(f"数据库：{db_path}")


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    root = Path(__file__).parent.parent.parent
    xml_dir = root / "data/raw/ictrp/2026_03"
    db_path = root / "data/silver/clinicaltrials.db"

    source_filter = sys.argv[1] if len(sys.argv) > 1 else None
    log.info(f"XML 目录：{xml_dir}")
    log.info(f"目标数据库：{db_path}")
    if source_filter:
        log.info(f"来源过滤：{source_filter}")

    run(xml_dir, db_path, source_filter)
