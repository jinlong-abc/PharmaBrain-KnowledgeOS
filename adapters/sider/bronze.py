"""
SIDER 铜层 Adapter

原始来源：http://sideeffects.embl.de/media/files/（SIDER 4.1，2015年定版，已停更）
镜像来源：https://github.com/dhimmel/SIDER4（原服务器 sideeffects.embl.de 已无法连通）

下载文件：
  meddra_all_se.tsv.gz        — 核心副作用映射（化合物×MedDRA不良事件，含PT+LLT）
  meddra_freq.tsv.gz          — 副作用发生频率区间（来自说明书百分比）
  meddra_all_indications.tsv.gz — 官方适应症（来自说明书，含NLP/人工标注标记）
  indications_processed.tsv   — dhimmel整理版适应症（含pubchem_id+drugbank_name，用于提取药物名称）

不下载：
  drug_names.tsv：原服务器已下线，从 indications_processed.tsv 中提取 CID→名称
  drug_atc_codes.tsv：原服务器已下线，GitHub镜像无此文件，atc_codes字段暂留NULL
  meddra.tsv：MedDRA付费层级数据，不完整，用途有限
  SDF/结构文件：SIDER不提供结构文件，结构从ChEMBL/PubChem获取
"""
import logging
import subprocess
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE_GH = "https://raw.githubusercontent.com/dhimmel/SIDER4/master"

_SOURCES = [
    {
        "filename": "meddra_all_se.tsv.gz",
        "url": f"{_BASE_GH}/download/meddra_all_se.tsv.gz",
        "desc": "副作用映射（化合物×MedDRA，含PT+LLT全量）",
        "required": True,
        "min_size": 500_000,
        "use_wget": True,   # GitHub大文件用wget更稳
    },
    {
        "filename": "meddra_freq.tsv.gz",
        "url": f"{_BASE_GH}/download/meddra_freq.tsv.gz",
        "desc": "副作用发生频率区间（说明书百分比，整个知识图谱唯一量化来源）",
        "required": True,
        "min_size": 500_000,
        "use_wget": True,
    },
    {
        "filename": "meddra_all_indications.tsv.gz",
        "url": f"{_BASE_GH}/download/meddra_all_indications.tsv.gz",
        "desc": "官方适应症（说明书，含NLP/人工标注标记）",
        "required": True,
        "min_size": 100_000,
        "use_wget": True,
    },
    {
        "filename": "indications_processed.tsv",
        "url": f"{_BASE_GH}/data/indications.tsv",
        "desc": "dhimmel整理版适应症（含pubchem_id+drugbank_name，用于提取CID→药物名称映射）",
        "required": True,
        "min_size": 10_000,
        "use_wget": False,
    },
]


class SIDERBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "sider" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest = folder / fname

            # 幂等：已下载且MD5已记录则跳过
            if dest.exists() and dest.stat().st_size > 0 and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [SIDER] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [SIDER] 下载 {src['desc']}...")
            ok = False
            if src.get("use_wget"):
                ok = self._wget_download(src["url"], dest)
            if not ok:
                try:
                    self._download_stream(src["url"], dest)
                    ok = True
                except Exception as e:
                    self.log.warning(f"  [SIDER] requests 失败，尝试 curl: {e}")
                    try:
                        self._curl_download(src["url"], dest)
                        ok = True
                    except Exception as e2:
                        ok = False
            if not ok:
                msg = f"  [SIDER] {fname} 下载失败"
                if src["required"]:
                    self.log.error(msg + "（必要文件，银层将无法构建）")
                else:
                    self.log.warning(msg + "（可选，跳过）")
                if dest.exists():
                    dest.unlink()
                continue

            size = dest.stat().st_size
            if size < src["min_size"]:
                self.log.error(
                    f"  [SIDER] {fname} 文件过小（{size} bytes < {src['min_size']}），"
                    "疑似下载失败或404，删除。"
                )
                dest.unlink()
                continue

            md5 = self._md5(dest)
            meta[fname] = {
                "url": src["url"],
                "md5": md5,
                "size_bytes": size,
            }
            meta_updated = True
            self.log.info(f"  完成：{size / 1e6:.1f} MB")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [SIDER] 完成：{len(downloaded)} 个文件")
        return downloaded

    # ---------------------------------------------------------------------- #
    # 内部方法                                                                 #
    # ---------------------------------------------------------------------- #

    def _wget_download(self, url: str, dest: Path) -> bool:
        """用 wget 下载（对 GitHub raw 大文件比 requests 更稳定）。"""
        try:
            result = subprocess.run(
                ["wget", "-q", "--timeout=60", "-O", str(dest), url],
                capture_output=True,
                timeout=300,
            )
            if result.returncode == 0 and dest.exists() and dest.stat().st_size > 0:
                return True
            self.log.warning(f"  wget 返回码 {result.returncode}: {result.stderr.decode()[:200]}")
            return False
        except Exception as e:
            self.log.warning(f"  wget 异常: {e}")
            return False
