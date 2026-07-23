"""
PubChem 铜层 Adapter

数据来源：NCBI PubChem FTP Extras
    https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/

下载策略：
    直接从 NCBI FTP 下载预计算的 CID 映射文件（不下载全量 SDF，太大）。
    这些 Extras 文件是 PubChem 维护的官方预计算表，直接可解析，无需 RDKit。

保留文件：
    CID-Synonym-filtered.gz  (~800 MB)  — CID → 同义词（过滤版，已去噪声）
                                          格式：CID<TAB>synonym（每行一个同义词）
                                          用途：名称 → CID 反查（ClinicalTrials 桥接）

    CID-InChI-Key.gz         (~7 GB)    — CID → InChIKey（实际约7.3GB，远大于预估）
                                          格式：CID<TAB>InChIKey
                                          用途：跨数据库结构标识符桥接（与 ChEMBL/UniChem）

    CID-Title.gz             (~200 MB)  — CID → 首选名称（IUPAC/商品名）
                                          格式：CID<TAB>preferred_name
                                          用途：compounds.preferred_name 字段

    CID-MeSH                 (~3 MB)    — CID → MeSH 药理学分类
                                          格式：CID<TAB>MeSH_heading（未压缩）
                                          用途：药物 MeSH 分类（与 ClinicalTrials 配合）

不下载：
    全量 SDF（数百 GB）         — 无需原始结构，InChIKey 已够桥接
    CID-SMILES.gz（~2 GB）     — SMILES 可从 ChEMBL 获得；PubChem SMILES 冗余
    CID-Parent.gz              — 父子 CID 关系，当前 Agent 不需要
    CID-LCSS.gz                — 安全数据表，与药物发现无关
    CID-Patent                 — 专利关联，金层待定
"""
import logging
import subprocess
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE_URL = "https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras"

_SOURCES = [
    {
        "filename": "CID-Synonym-filtered.gz",
        "desc": "CID→同义词（过滤版，~800 MB）",
        "required": True,
        "min_size": 200_000_000,   # 压缩后 ~800MB，保守验证
    },
    {
        "filename": "CID-InChI-Key.gz",
        "desc": "CID→InChIKey（实际~7 GB，用 wget -c 断点续传）",
        "required": False,          # 文件巨大容易中断，设为可选不阻塞其它文件
        "min_size": 1_000_000_000,  # 至少 1 GB 才算有效
    },
    {
        "filename": "CID-Title.gz",
        "desc": "CID→首选名称（~200 MB）",
        "required": False,
        "min_size": 50_000_000,
    },
    {
        "filename": "CID-MeSH",
        "desc": "CID→MeSH 药理学分类（~3 MB，未压缩）",
        "required": False,
        "min_size": 500_000,
    },
]


class PubChemBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "pubchem" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest = folder / fname

            # 跳过已下载且足够大的文件
            if dest.exists() and dest.stat().st_size > src["min_size"]:
                self.log.info(f"铜层 [PubChem] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            url = f"{_BASE_URL}/{fname}"
            self.log.info(f"铜层 [PubChem] 下载 {src['desc']}...")
            self.log.info(f"  URL: {url}")

            ok = False
            try:
                # NCBI FTP 大文件用 curl -C -（断点续传）；CID-InChI-Key.gz 实际 ~7 GB
                self._curl_resume(url, dest)
                ok = True
            except Exception as e:
                self.log.error(f"  [PubChem] {fname} 下载失败: {e}")

            if not ok:
                if dest.exists():
                    dest.unlink()
                if src["required"]:
                    self.log.error(f"  [PubChem] {fname} 是必要文件，终止。")
                    return downloaded
                else:
                    self.log.warning(f"  [PubChem] {fname} 可选，跳过继续。")
                continue

            size = dest.stat().st_size
            if size < src["min_size"]:
                self.log.error(
                    f"  [PubChem] {fname} 文件过小（{size/1e6:.1f} MB），删除。"
                )
                dest.unlink()
                if src["required"]:
                    return downloaded
                continue

            md5 = self._md5(dest)
            meta[fname] = {"url": url, "md5": md5, "size_bytes": size}
            meta_updated = True
            self.log.info(f"  完成：{size/1e6:.0f} MB，md5={md5[:8]}...")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [PubChem] 完成：{len(downloaded)} 个文件")
        return downloaded

    def _curl_resume(self, url: str, dest: Path):
        """
        用 curl -C -（断点续传）下载大文件到 dest。
        dest 可以是已存在的部分文件，-C - 自动从已下载的偏移继续。
        --max-time 14400（4小时）覆盖 CID-InChI-Key.gz 的 7+ GB 体积。
        """
        self.log.info(f"  curl -C - 断点续传（4h 超时）...")
        cmd = [
            "curl", "-L", "-C", "-",
            "--retry", "10",
            "--retry-delay", "30",
            "--retry-all-errors",
            "--connect-timeout", "60",
            "--max-time", "14400",    # 4 小时
            "--silent", "--show-error",
            "-o", str(dest), url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=14500)  # subprocess 层面给多 100s 余量
        if result.returncode != 0:
            raise RuntimeError(
                f"curl 失败 (code={result.returncode}): {result.stderr.strip()[-300:]}"
            )
