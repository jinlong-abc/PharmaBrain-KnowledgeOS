"""
Thera-SAbDab 铜层 Adapter

数据来源：牛津大学 OPIG 组 Therapeutic Structural Antibody Database
    https://opig.stats.ox.ac.uk/webapps/newsabdab/therasabdab/

下载文件：

    TherapeuticAbDb.csv  (~2-5 MB)  — 全量治疗性抗体宽表（必要）
        来源：Thera-SAbDab 官方 CSV 下载接口
        字段：INN名、靶点、Format、序列、CDR、PDB ID、研发阶段、审批状态、同种型
        覆盖：全球 FDA/EMA 已批准 + 临床在研抗体（~1500 条）

    sabdab_summary_all.tsv  (~80-120 MB)  — SAbDab 全量结构摘要（冗余备用）
        来源：SAbDab 全库 TSV 导出（不限治疗性，覆盖所有 PDB 抗体结构）
        字段：pdb_id、链标识符、抗原名称/类型、分辨率、晶体日期、治疗性抗体名称
        为什么冗余下载：
          ① TherapeuticAbDb.csv 中 PDB ID 列表可能不完整（新结构晚于数据库更新）
          ② sabdab_summary_all 提供每条结构的分辨率/晶体类型/有无抗原等元数据，
             用于 structures 表的 resolution_a / has_antigen 字段
          ③ 铜层永久留存，未来银层如需增加结构质量过滤可直接从此文件读取

不下载：
    全量 mmCIF 结构文件  — 已在 pdb.db 铜/银层管理；这里只存 PDB ID 索引
    IMGT VDJ 参考序列   — 生殖系分配用 Python 库（ANARCI）在线计算，不单独存文件
    Thera-SAbDab API   — 实时 REST API 仅用于验证，不适合批量下载
    FDA Purple Book    — openFDA API 限速，审批日期可从 TherapeuticAbDb 推断
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

# Thera-SAbDab 主 CSV（含序列/结构数据，实际路径来自主页 href 探查）
_THERA_CSV_URL = (
    "https://opig.stats.ox.ac.uk"
    "/webapps/sabdab-sabpred/static/downloads/TheraSAbDab_SeqStruc_OnlineDownload.csv"
)

# SAbDab 全量结构摘要（正确 URL 来自页面 #downloads 区域探查）
_SABDAB_SUMMARY_URL = (
    "https://opig.stats.ox.ac.uk"
    "/webapps/sabdab-sabpred/sabdab/summary/all/"
)

_SOURCES = [
    {
        "filename": "TheraSAbDab_SeqStruc_OnlineDownload.csv",
        "url": _THERA_CSV_URL,
        "desc": "全量治疗性抗体宽表（含序列，~640 KB）",
        "required": True,
        "min_size": 100_000,
    },
    {
        "filename": "sabdab_summary_all.tsv",
        "url": _SABDAB_SUMMARY_URL,
        "desc": "SAbDab 全量结构摘要（~8 MB，20K 条 PDB 抗体结构）",
        "required": False,
        "min_size": 1_000_000,
    },
]


class TheraSAbDabBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "therasabdab" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest  = folder / fname

            if dest.exists() and dest.stat().st_size > src["min_size"]:
                self.log.info(f"铜层 [TheraSAbDab] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            url = src["url"]
            self.log.info(f"铜层 [TheraSAbDab] 下载 {src['desc']}...")
            self.log.info(f"  URL: {url}")

            ok = False
            try:
                self._download_stream(url, dest, timeout=(30, 600))
                ok = True
            except Exception as e:
                self.log.warning(f"  requests 失败，尝试 curl: {e}")
                try:
                    self._curl_download(url, dest)
                    ok = True
                except Exception as e2:
                    self.log.error(f"  [TheraSAbDab] {fname} 下载失败: {e2}")

            if not ok:
                if dest.exists():
                    dest.unlink()
                if src["required"]:
                    self.log.error(f"  [TheraSAbDab] {fname} 是必要文件，终止。")
                    return downloaded
                else:
                    self.log.warning(f"  [TheraSAbDab] {fname} 可选，跳过继续。")
                continue

            size = dest.stat().st_size
            if size < src["min_size"]:
                self.log.error(
                    f"  [TheraSAbDab] {fname} 文件过小（{size/1e3:.1f} KB），"
                    f"可能是错误页面，删除。"
                )
                dest.unlink()
                if src["required"]:
                    return downloaded
                continue

            md5 = self._md5(dest)
            meta[fname] = {"url": url, "md5": md5, "size_bytes": size}
            meta_updated = True
            self.log.info(f"  完成：{size/1e6:.1f} MB，md5={md5[:8]}...")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"]   = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [TheraSAbDab] 完成：{len(downloaded)} 个文件")
        return downloaded
