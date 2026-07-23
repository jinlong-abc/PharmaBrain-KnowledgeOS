"""
Open Targets 铜层 Adapter

下载策略：
  从 EBI FTP 下载 Open Targets Platform Parquet 文件（版本 25.12）。
  Parquet 格式每个"表"是一个目录，包含多个 part-*.snappy.parquet 分片文件。

铜层下载清单（25.12 实际路径）：
  target/                       — 靶点元数据（~60k 条，含人类及其他物种）
  disease/                      — 疾病本体（~30k EFO/MONDO/HP 条目）
  drug_molecule/                — 药物基本信息（ChEMBL ID、名称、临床期）
  drug_mechanism_of_action/     — 药物作用机制（MoA、actionType、靶点）
  association_overall_direct/   — 预计算靶点↔疾病总分（全量）
  evidence_chembl/              — 临床药物证据
  evidence_gwas_credible_sets/  — GWAS 遗传关联（可信集）
  evidence_eva/                 — EVA/ClinVar 胚系变异证据

路径变更说明（相比旧版 24.x 及以前）：
  旧：output/etl/parquet/<name>/   新：output/<name>/
  旧：associationByOverallDirect   新：association_overall_direct
  旧：evidence/sourceId=chembl     新：evidence_chembl/
  旧：drugs/（混合）               新：drug_molecule/ + drug_mechanism_of_action/（拆分）

铜层职责：
  - 下载并保存原始 Parquet 文件（幂等：目录非空则跳过）
  - 记录每个目录的文件数量和总大小到 meta.json
"""
import re
import time
from pathlib import Path
import logging

import requests

from core.base_bronze import BaseBronze

_FTP_BASE = "https://ftp.ebi.ac.uk/pub/databases/opentargets/platform"

# (本地子目录名, FTP output/ 下的子目录名)
# 注意：disease/ 是单文件（disease.parquet），其余是 part-*.snappy.parquet 分片
# drug_mechanism_of_action/ 在 25.12 是空目录；MoA 数据改在 known_drug/ 里
_DATASETS = [
    ("target",                      "target"),
    ("disease",                     "disease"),
    ("drug_molecule",               "drug_molecule"),
    ("known_drug",                  "known_drug"),
    ("association_overall_direct",  "association_overall_direct"),
    ("evidence_chembl",             "evidence_chembl"),
    ("evidence_gwas_credible_sets", "evidence_gwas_credible_sets"),
    ("evidence_eva",                "evidence_eva"),
]

_DEFAULT_OT_VERSION = "25.12"


class OpenTargetsBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "opentargets" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        ot_version = meta.get("ot_version", _DEFAULT_OT_VERSION)
        base_url = f"{_FTP_BASE}/{ot_version}/output"

        all_files: list[Path] = []
        meta_updated = False

        for local_name, ftp_name in _DATASETS:
            dest_dir = folder / local_name
            dest_dir.mkdir(exist_ok=True)

            existing = sorted(dest_dir.glob("*.parquet"))
            if existing:
                self.log.info(
                    f"铜层 [OT] {local_name}/ 已有 {len(existing)} 个文件，跳过。"
                )
                all_files.extend(existing)
                continue

            ftp_url = f"{base_url}/{ftp_name}"
            self.log.info(f"铜层 [OT] 下载 {local_name}/...")

            downloaded = self._download_parquet_dir(ftp_url, dest_dir)
            all_files.extend(downloaded)

            total_bytes = sum(f.stat().st_size for f in downloaded)
            meta[local_name] = {
                "file_count": len(downloaded),
                "total_mb": round(total_bytes / 1e6, 1),
            }
            meta_updated = True
            self.log.info(
                f"  {local_name}/：{len(downloaded)} 文件，{total_bytes / 1e6:.1f} MB"
            )

        if meta_updated:
            meta["ot_version"] = ot_version
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [OT] 完成：{len(all_files)} 个 Parquet 文件")
        return all_files

    def _download_parquet_dir(self, ftp_dir_url: str, dest_dir: Path) -> list[Path]:
        """
        从 FTP Apache 目录索引页解析 .parquet 文件名，逐个下载。
        25.12 文件名格式：part-00000-<uuid>-c000.snappy.parquet
        EBI FTP 的 SSL 握手不稳定，目录列表请求也优先用 curl。
        """
        html = self._fetch_dir_html(ftp_dir_url)

        # 先匹配分片文件（part-*），再兼容单文件（如 disease.parquet）
        filenames = re.findall(r'href="(part-[^"]+\.parquet)"', html)
        if not filenames:
            filenames = re.findall(r'href="([^"?/]+\.parquet)"', html)
        if not filenames:
            raise RuntimeError(
                f"目录 {ftp_dir_url} 未找到 .parquet 文件。\n"
                f"请确认版本号正确，当前最新：25.12。\n"
                f"可手动访问：{ftp_dir_url}/"
            )

        downloaded = []
        for i, fname in enumerate(filenames):
            dest = dest_dir / fname
            if dest.exists() and dest.stat().st_size > 0:
                downloaded.append(dest)
                continue
            url = f"{ftp_dir_url}/{fname}"
            self._download_stream(url, dest)
            downloaded.append(dest)
            if (i + 1) % 10 == 0:
                self.log.info(f"  进度 {i + 1}/{len(filenames)}")
            time.sleep(0.1)

        return downloaded

    def _fetch_dir_html(self, ftp_dir_url: str) -> str:
        """
        获取 FTP 目录索引页 HTML。
        优先用 curl（EBI FTP 的 SSL 握手不稳定，requests 经常 EOF），
        失败时再用 requests 兜底。
        """
        import subprocess
        url = ftp_dir_url.rstrip("/") + "/"
        result = subprocess.run(
            ["curl", "-sL", "--max-time", "30", "--retry", "2", url],
            capture_output=True, text=True,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
        # curl 失败时 fallback 到 requests
        try:
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            return resp.text
        except Exception as e:
            raise RuntimeError(f"无法获取目录列表 {ftp_dir_url}: {e}")
