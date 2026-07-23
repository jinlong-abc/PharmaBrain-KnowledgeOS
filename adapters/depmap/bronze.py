"""
DepMap 铜层 Adapter

来源：https://depmap.org/portal/download/all/（DepMap Public 24Q2）
文件托管在 FigShare，无需注册，直接下载。

下载文件：
  CRISPRGeneEffect.csv          — 核心：基因 × 细胞系 CRISPR 依赖性分值矩阵（Chronos）
  CRISPRGeneDependency.csv      — 依赖概率矩阵（0-1，与 GeneEffect 互补）
  Model.csv                     — 细胞系元数据（癌种/组织/MSI/TMB/CCLE_ID）
  OmicsExpressionProteinCoding  — 细胞系基因表达谱（TPM log1p，蛋白编码基因）
  AchillesCommonEssentialControls.csv — 必需基因阳性对照名单（质控用）

不下载：
  原始 fastq / 计数矩阵        — 计算已完成，GeneEffect 是最终结果
  蛋白质组学 (CCLE_proteomics) — 覆盖细胞系数量少（~400 vs 1000+），暂不纳入
  旧版 CCLE RNAseq             — 已被 OmicsExpression 替代
  突变/CNV 文件                 — 暂不进银层（场景专，待金层实际需要时再加）
"""
import logging
from pathlib import Path

import requests

from core.base_bronze import BaseBronze

# DepMap 24Q2 FigShare article ID: 25880521
# 通过 DepMap portal API 解析实际下载链接；API 失败时 fallback 到已知直链。
_DEPMAP_API = "https://api.depmap.org/api/download/files"
_RELEASE    = "DepMap Public 24Q2"

# FigShare 直链（24Q2，2024-06，ndownloader 子域名可绕过 WAF）
# 文件 ID 来自 https://api.figshare.com/v2/articles/25880521
_FIGSHARE_FALLBACK: dict[str, str] = {
    "Model.csv": (
        "https://ndownloader.figshare.com/files/46489732"
    ),
    "CRISPRGeneEffect.csv": (
        "https://ndownloader.figshare.com/files/46489063"
    ),
    "CRISPRGeneDependency.csv": (
        "https://ndownloader.figshare.com/files/46489021"
    ),
    "OmicsExpressionProteinCodingGenesTPMLogp1.csv": (
        "https://ndownloader.figshare.com/files/46490878"
    ),
    "AchillesCommonEssentialControls.csv": (
        "https://ndownloader.figshare.com/files/46486180"
    ),
}

# requests 下载时需要模拟浏览器，否则 ndownloader 返回 403
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "Chrome/122.0.0.0 Safari/537.36"
    )
}

_SOURCES = [
    {
        "filename": "Model.csv",
        "desc": "细胞系元数据（癌种/组织/MSI/TMB，~2MB）",
        "required": True,
        "min_size": 100_000,
    },
    {
        "filename": "CRISPRGeneEffect.csv",
        "desc": "CRISPR 依赖性分值矩阵（宽表，Chronos，~200MB）",
        "required": True,
        "min_size": 50_000_000,
    },
    {
        "filename": "CRISPRGeneDependency.csv",
        "desc": "CRISPR 依赖概率矩阵（宽表，0-1，铜层冗余备用，~200MB）",
        "required": False,
        "min_size": 50_000_000,
    },
    {
        "filename": "OmicsExpressionProteinCodingGenesTPMLogp1.csv",
        "desc": "细胞系基因表达谱 TPM log1p（宽表，铜层冗余备用，~150MB）",
        "required": False,
        "min_size": 20_000_000,
    },
    {
        "filename": "AchillesCommonEssentialControls.csv",
        "desc": "必需基因阳性对照名单（质控用，极小）",
        "required": False,
        "min_size": 1_000,
    },
]


class DepMapBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "depmap" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        # 尝试从 DepMap API 获取当前版本的实际下载链接
        api_urls = self._fetch_api_urls()
        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest  = folder / fname

            if dest.exists() and dest.stat().st_size > src["min_size"] \
                    and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [DepMap] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            # 优先用 API 链接，fallback 到已知 FigShare 直链
            url = api_urls.get(fname) or _FIGSHARE_FALLBACK.get(fname)
            if not url:
                self.log.warning(f"  [DepMap] {fname} 无下载链接，跳过。")
                continue

            self.log.info(f"铜层 [DepMap] 下载 {src['desc']}...")
            ok = False
            try:
                # ndownloader 需要浏览器 UA，直接用 curl（-L 跟重定向，-A 设 UA）
                self._curl_download_ua(url, dest)
                ok = True
            except Exception as e:
                self.log.error(f"  下载失败: {e}")

            if not ok:
                if dest.exists():
                    dest.unlink()
                if src["required"]:
                    self.log.error(f"  [DepMap] {fname} 下载失败（必要文件）")
                else:
                    self.log.warning(f"  [DepMap] {fname} 下载失败（可选，跳过）")
                continue

            size = dest.stat().st_size
            if size < src["min_size"]:
                self.log.error(
                    f"  [DepMap] {fname} 文件过小（{size/1e6:.1f}MB），删除。"
                )
                dest.unlink()
                continue

            md5 = self._md5(dest)
            meta[fname] = {"url": url, "md5": md5, "size_bytes": size}
            meta_updated = True
            self.log.info(f"  完成：{size/1e6:.1f} MB")
            downloaded.append(dest)

        if meta_updated:
            meta["release"]       = _RELEASE
            meta["version_tag"]   = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [DepMap] 完成：{len(downloaded)} 个文件")
        return downloaded

    def _curl_download_ua(self, url: str, dest: Path):
        """带浏览器 User-Agent 的 curl 下载（ndownloader.figshare.com 需要）。"""
        import subprocess
        tmp = dest.with_suffix(".tmp")
        ua  = _HEADERS["User-Agent"]
        cmd = [
            "curl", "-L", "--max-redirs", "10",
            "-A", ua,
            "--connect-timeout", "30", "--max-time", "3600",
            "--retry", "3", "--retry-delay", "10",
            "--silent", "--show-error",
            "-o", str(tmp), url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            if tmp.exists():
                tmp.unlink()
            raise RuntimeError(f"curl 失败: {result.stderr.strip()}")
        tmp.rename(dest)

    def _fetch_api_urls(self) -> dict[str, str]:
        """
        通过 DepMap portal API 获取当前版本的实际文件下载链接。
        返回 {filename: url}；失败时返回空字典（由 fallback 接管）。
        """
        try:
            self.log.info(f"  [DepMap] 查询 API 下载链接（{_RELEASE}）...")
            r = requests.get(
                _DEPMAP_API,
                params={"releaseName": _RELEASE},
                timeout=15,
            )
            r.raise_for_status()
            data = r.json()
            # API 返回格式（示例）：
            # [{"fileName": "Model.csv", "downloadUrl": "https://..."}, ...]
            result = {}
            for item in data:
                fn  = item.get("fileName") or item.get("filename") or ""
                url = item.get("downloadUrl") or item.get("url") or ""
                if fn and url:
                    result[fn] = url
            self.log.info(f"    API 返回 {len(result)} 个链接")
            return result
        except Exception as e:
            self.log.warning(f"  [DepMap] API 查询失败，将使用 FigShare 直链: {e}")
            return {}
