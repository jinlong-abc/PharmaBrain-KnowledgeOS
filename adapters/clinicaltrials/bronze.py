"""
ClinicalTrials 铜层 Adapter

数据来源：AACT（Aggregate Analysis of ClinicalTrials.gov）
    https://aact.ctti-clinicaltrials.org/
    由 Duke 大学维护，每日同步 ClinicalTrials.gov，已拆分为 ~50 张关系表，
    以 pipe-delimited（| 分隔）文本文件提供。比直接解析原始 XML（AllPublicXML.zip ~9GB）
    简单得多，是学术界标准用法。

下载策略：
    下载整包 ZIP（pipe-delimited-export.zip），解压后只保留需要的 .txt 文件。
    整包比逐个下载更可靠（单次连接，不受 50 个文件的重试风险）。

保留文件（必需）：
    studies.txt             — 核心元数据（NCT_ID/状态/分期/入组/日期）
    interventions.txt       — 药物干预（名称→药化数据库桥接入口）
    conditions.txt          — 适应症自由文本
    browse_conditions.txt   — NLM MeSH 疾病标注（标准化路径）
    browse_interventions.txt — NLM MeSH 药物分类标注

保留文件（铜层冗余备用）：
    designs.txt             — 随机化/盲法/干预模型
    calculated_values.txt   — 预计算的入组统计

不保留（解压后删除节省磁盘）：
    facilities / contacts / documents / baseline / outcome_measurements 等
    ——研究地点/联系人/详细结果对 Agent 无价值；长文本留铜层原 ZIP 供 RAG
"""
import logging
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import requests

from core.base_bronze import BaseBronze

_SNAPSHOTS_URL = (
    "https://aact.ctti-clinicaltrials.org/downloads/snapshots?type=flatfiles"
)
# 已知可用的 flatfiles 直链（fallback，2026-03-17）
_FLATFILES_FALLBACK = (
    "https://ctti-aact.nyc3.digitaloceanspaces.com/h2pa5zkrl11une8dagqey639j34c"
)


def _find_latest_aact_url() -> str:
    """
    从 AACT /downloads/snapshots?type=flatfiles 页面动态解析最新 flatfiles URL。
    该页面 HTML 里直接嵌入 DigitalOcean Spaces 直链，第一个就是最新的。
    fallback：已知可用的硬编码直链。

    注意：flatfiles 和 pgdump 是两种下载，URL 不同：
      pgdump    → /downloads/snapshots?type=pgdump    → postgres.dmp（PostgreSQL dump）
      flatfiles → /downloads/snapshots?type=flatfiles → *.txt 文件（pipe-delimited）
    """
    import re
    try:
        r = requests.get(_SNAPSHOTS_URL, timeout=20)
        urls = re.findall(
            r'https://ctti-aact\.nyc3\.digitaloceanspaces\.com/[^\s"\'<>]+',
            r.text,
        )
        if urls:
            return urls[0]
    except Exception:
        pass
    return _FLATFILES_FALLBACK

# 解压后必须保留的文件（其余删除节省磁盘）
_KEEP_FILES = {
    # 必需（银层直接使用）
    "studies.txt",
    "interventions.txt",
    "conditions.txt",
    "browse_conditions.txt",
    "browse_interventions.txt",
    # 铜层冗余备用
    "designs.txt",
    "calculated_values.txt",
    "eligibilities.txt",
}


class ClinicalTrialsBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "clinical_trials" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        # 检查核心文件是否已存在（跳过重下载）
        core_files = [folder / f for f in _KEEP_FILES if (folder / f).exists()]
        if (folder / "studies.txt").exists() and \
                (folder / "studies.txt").stat().st_size > 1_000_000:
            self.log.info(
                f"铜层 [ClinicalTrials] 核心文件已存在（{len(core_files)} 个），跳过下载。"
            )
            return [folder / f for f in _KEEP_FILES if (folder / f).exists()]

        # 自动找最新可用日期的 ZIP
        self.log.info("铜层 [ClinicalTrials] 查找最新可用日期文件...")
        zip_url = _find_latest_aact_url()
        self.log.info(f"  URL: {zip_url}")

        # 下载整包 ZIP（约 2-3 GB）
        zip_path = folder / "pipe-delimited-export.zip"
        if not (zip_path.exists() and zip_path.stat().st_size > 100_000_000):
            self.log.info(
                "铜层 [ClinicalTrials] 下载 AACT pipe-delimited-export.zip（约 2-3 GB）..."
            )
            try:
                self._download_stream(zip_url, zip_path)
            except Exception as e:
                self.log.warning(f"  requests 失败，尝试 curl: {e}")
                try:
                    self._curl_download(zip_url, zip_path)
                except Exception as e2:
                    self.log.error(f"  [ClinicalTrials] ZIP 下载失败: {e2}")
                    return []

            size_mb = zip_path.stat().st_size / 1e6
            self.log.info(f"  下载完成：{size_mb:.0f} MB")
            if size_mb < 100:
                self.log.error("  文件过小，疑似下载失败，终止。")
                zip_path.unlink()
                return []

        # 解压：只保留 _KEEP_FILES 中的文件
        self.log.info("铜层 [ClinicalTrials] 解压所需文件...")
        extracted: list[Path] = []
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                all_names = zf.namelist()
                self.log.info(f"  ZIP 内共 {len(all_names)} 个文件")

                for name in all_names:
                    # ZIP 内可能有子目录前缀，取文件名部分匹配
                    basename = Path(name).name
                    if basename not in _KEEP_FILES:
                        continue

                    dest = folder / basename
                    if dest.exists() and dest.stat().st_size > 0:
                        self.log.info(f"  {basename} 已存在，跳过。")
                        extracted.append(dest)
                        continue

                    self.log.info(f"  解压 {basename}...")
                    with zf.open(name) as src_f, open(dest, "wb") as out_f:
                        while True:
                            chunk = src_f.read(65536)
                            if not chunk:
                                break
                            out_f.write(chunk)

                    size_mb = dest.stat().st_size / 1e6
                    self.log.info(f"    → {size_mb:.1f} MB")
                    extracted.append(dest)

        except zipfile.BadZipFile as e:
            self.log.error(f"  [ClinicalTrials] ZIP 损坏：{e}")
            return []

        # 记录 meta
        meta["version_tag"] = version_tag
        meta["download_date"] = self._now_iso()
        meta["zip_size_bytes"] = zip_path.stat().st_size
        meta["zip_md5"] = self._md5(zip_path)
        meta["extracted_files"] = [p.name for p in extracted]
        self._write_meta(meta_path, meta)

        self.log.info(
            f"铜层 [ClinicalTrials] 完成：{len(extracted)} 个文件已解压"
        )
        return extracted
