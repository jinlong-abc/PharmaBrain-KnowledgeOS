"""
CAMP (CAMPR4) 银层 Adapter

从铜层 HTML 文件解析 3 张表：
    amp_sequences  — AMP 序列主表
    amp_activities — 活性数据（MIC / 溶血 / 靶标）
    amp_families   — AMP 家族注释（占位，CAMP 无家族字段直接输出）
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Generator

from core.base_silver import BaseSilver


class CAMPSilver(BaseSilver):

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS amp_sequences (
                camp_id         TEXT PRIMARY KEY,
                name            TEXT,
                sequence        TEXT,
                length          INTEGER,
                source_organism TEXT,
                is_synthetic    INTEGER DEFAULT 0,
                pubmed_id       TEXT,
                validated       TEXT,
                comment         TEXT,
                version_tag     TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_camp_seq_len
                ON amp_sequences(length);

            CREATE TABLE IF NOT EXISTS amp_activities (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                camp_id         TEXT NOT NULL,
                activity_type   TEXT,
                gram_nature     TEXT,
                target_info     TEXT,
                hemolytic_info  TEXT,
                version_tag     TEXT,
                FOREIGN KEY (camp_id) REFERENCES amp_sequences(camp_id)
            );
            CREATE INDEX IF NOT EXISTS idx_camp_act_id
                ON amp_activities(camp_id);
            CREATE INDEX IF NOT EXISTS idx_camp_act_type
                ON amp_activities(activity_type);
        """)
        self.conn.commit()

    # ------------------------------------------------------------------ #
    # 入口                                                                 #
    # ------------------------------------------------------------------ #

    def run(self, folder: Path, version_tag: str, force: bool = False) -> dict:
        if force:
            self.conn.executescript("""
                DELETE FROM amp_activities;
                DELETE FROM amp_sequences;
            """)
            self.conn.commit()

        records_dir = folder / "records"
        if not records_dir.exists():
            self.log.error(f"  ✗ records 目录不存在：{records_dir}")
            return {"sequences": 0, "activities": 0}

        html_files = list(records_dir.glob("CAMPSQ*.html"))
        self.log.info(f"  解析 {len(html_files)} 个 HTML 文件…")

        seq_rows:  list[tuple] = []
        act_rows:  list[tuple] = []
        seen_ids:  set[str]    = set()
        batch_size = 500

        for path in html_files:
            camp_id = path.stem   # CAMPSQ12088

            if camp_id in seen_ids:
                continue
            seen_ids.add(camp_id)

            try:
                html = path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue

            rec = self._parse_record(html)
            if rec is None:
                continue

            seq_rows.append((
                camp_id,
                rec.get("name"),
                rec.get("sequence"),
                len(rec["sequence"]) if rec.get("sequence") else None,
                rec.get("source"),
                1 if rec.get("is_synthetic") else 0,
                rec.get("pubmed"),
                rec.get("validated"),
                rec.get("comment"),
                version_tag,
            ))

            for act in rec.get("activities", []):
                act_rows.append((
                    camp_id,
                    act.get("type"),
                    act.get("gram_nature"),
                    act.get("target"),
                    act.get("hemolytic"),
                    version_tag,
                ))

            # 分批写入
            if len(seq_rows) >= batch_size:
                self._flush(seq_rows, act_rows)
                seq_rows.clear()
                act_rows.clear()

        if seq_rows:
            self._flush(seq_rows, act_rows)

        n_seq = self.conn.execute("SELECT COUNT(*) FROM amp_sequences").fetchone()[0]
        n_act = self.conn.execute("SELECT COUNT(*) FROM amp_activities").fetchone()[0]
        stats = {"sequences": n_seq, "activities": n_act}
        self.log.info(f"银层 [CAMP] 完成：{stats}")
        return stats

    def _flush(self, seq_rows, act_rows):
        self.conn.executemany("""
            INSERT OR REPLACE INTO amp_sequences
            (camp_id, name, sequence, length, source_organism, is_synthetic,
             pubmed_id, validated, comment, version_tag)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, seq_rows)
        self.conn.executemany("""
            INSERT INTO amp_activities
            (camp_id, activity_type, gram_nature, target_info, hemolytic_info, version_tag)
            VALUES (?,?,?,?,?,?)
        """, act_rows)
        self.conn.commit()

    # ------------------------------------------------------------------ #
    # HTML 解析                                                            #
    # ------------------------------------------------------------------ #

    def _parse_record(self, html: str) -> dict | None:
        """
        解析详情页 HTML，返回 dict 或 None（页面无效）。

        CAMP 详情页结构：<td> 标签两两成对，奇数为标签名，偶数为值。
        例：<td>Title :</td><td>OLAP-1</td>
        """
        if "CAMPSQ" not in html or "Sequence:" not in html:
            return None

        def strip_tags(s: str) -> str:
            return re.sub(r"<[^>]+>", "", s).strip()

        # 提取所有 <td> 内容，过滤空白
        cells = [strip_tags(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", html, re.DOTALL | re.I)]
        cells = [c for c in cells if c]

        # 构建 label → value 映射（奇数 label 以 ":" 结尾，偶数为值）
        fields: dict[str, str] = {}
        for i in range(len(cells) - 1):
            label = cells[i].rstrip(":").strip().lower()
            value = cells[i + 1]
            # 检查当前是 label（以 : 结尾或是已知字段名）
            if cells[i].endswith(":") or cells[i].endswith(": "):
                fields[label] = value

        def get(*keys) -> str | None:
            for k in keys:
                v = fields.get(k.lower())
                if v:
                    return v
            return None

        rec: dict = {}
        rec["name"]      = get("title", "name")
        rec["source"]    = get("source", "source organism")
        rec["pubmed"]    = get("pubmed", "pubmed id")
        rec["validated"] = get("validated")
        rec["comment"]   = get("comment")

        # 序列字段（标签是 "Sequence:" 无空格）
        seq_raw = get("sequence") or ""
        # 保留原始序列（CAMP 有非标准氨基酸表示如 C8R）
        rec["sequence"] = seq_raw.strip() or None

        # 合成判断
        source = (rec.get("source") or "").lower()
        rec["is_synthetic"] = "synthetic" in source or "chemically" in source

        # 活性信息
        activity_type = get("activity")
        gram          = get("gram nature", "gram")
        target        = get("target")
        hemolytic     = get("hemolytic activity", "hemolytic")

        if activity_type or target or hemolytic:
            rec["activities"] = [{
                "type": activity_type,
                "gram_nature": gram,
                "target": target,
                "hemolytic": hemolytic,
            }]
        else:
            rec["activities"] = []

        return rec if rec.get("sequence") or rec.get("name") else None
