"""
KEGG 铜层 Adapter

下载策略：
  第一步：7 个批量文本文件（各一次 curl）
  第二步：每条人类通路的详情文件（~370 次 curl，含 DESCRIPTION/CLASS/DRUG 等）

批量文件说明：
  pathway_list.tsv    /list/pathway/hsa     → 通路 ID + 名称
  pathway_links.tsv   /link/pathway/hsa     → 基因→通路 映射（全量，~35k行）
  gene_list.tsv       /list/hsa             → 人类基因 ID + 符号 + 描述
  uniprot_conv.tsv    /conv/uniprot/hsa     → KEGG基因ID → UniProt accession
  ncbi_conv.tsv       /conv/ncbi-geneid/hsa → KEGG基因ID → NCBI Gene ID
  compound_list.tsv   /list/compound        → 化合物 ID + 名称
  drug_list.tsv       /list/drug            → 药物 ID + 名称

注意：KEGG API 只支持 HTTPS（HTTP 会 301），curl -L 自动跟随；
      SSL 偶发错误通过 --retry-all-errors 自动重试。
"""
import subprocess
import time
from pathlib import Path
import logging

from core.base_bronze import BaseBronze

_BASE = "https://rest.kegg.jp"
_RATE_DELAY = 0.35   # ~3 req/s，保持在 KEGG 服务器限速以内

_BULK_SOURCES = [
    {"filename": "pathway_list.tsv",  "path": "list/pathway/hsa"},
    {"filename": "pathway_links.tsv", "path": "link/pathway/hsa"},
    {"filename": "gene_list.tsv",     "path": "list/hsa"},
    {"filename": "uniprot_conv.tsv",  "path": "conv/uniprot/hsa"},
    {"filename": "ncbi_conv.tsv",     "path": "conv/ncbi-geneid/hsa"},
    {"filename": "compound_list.tsv", "path": "list/compound"},
    {"filename": "drug_list.tsv",     "path": "list/drug"},
]


class KEGGBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "kegg" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)
        meta_updated = False

        downloaded: list[Path] = []

        # ---- 第一步：批量文件 ----------------------------------------- #
        for src in _BULK_SOURCES:
            dest = folder / src["filename"]
            if dest.exists() and dest.stat().st_size > 0 and meta.get(src["filename"]):
                self.log.info(f"铜层 [KEGG] {src['filename']} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [KEGG] 下载 {src['filename']}...")
            self._kegg_get(f"{_BASE}/{src['path']}", dest)
            meta[src["filename"]] = {"size_bytes": dest.stat().st_size}
            meta_updated = True
            downloaded.append(dest)
            time.sleep(_RATE_DELAY)

        # ---- 第二步：逐条通路详情 ---------------------------------------- #
        pathways_dir = folder / "pathways"
        pathways_dir.mkdir(exist_ok=True)

        # 从已下载的 pathway_list.tsv 中读取通路 ID
        list_file = folder / "pathway_list.tsv"
        pathway_ids = [
            line.split("\t")[0].strip()
            for line in list_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

        missing = [
            pid for pid in pathway_ids
            if not (pathways_dir / f"{pid}.txt").exists()
        ]
        self.log.info(
            f"铜层 [KEGG] 通路详情：{len(missing)} 待下载 / {len(pathway_ids)} 总计"
        )

        for i, pid in enumerate(missing):
            dest_file = pathways_dir / f"{pid}.txt"
            self._kegg_get(f"{_BASE}/get/{pid}", dest_file)
            time.sleep(_RATE_DELAY)
            if (i + 1) % 50 == 0:
                self.log.info(f"  通路进度 {i + 1}/{len(missing)}")

        pathway_files = sorted(pathways_dir.glob("*.txt"))
        downloaded.extend(pathway_files)

        # ---- 写 meta ---------------------------------------------------- #
        if meta_updated or missing:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            meta["total_pathways"] = len(pathway_ids)
            self._write_meta(meta_path, meta)

        self.log.info(
            f"铜层 [KEGG] 完成：{len(_BULK_SOURCES)} 批量文件 + {len(pathway_files)} 通路详情"
        )
        return downloaded

    def _kegg_get(self, url: str, dest: Path):
        """文本文件下载，带重试，无进度条（文件小不需要）。"""
        tmp = dest.with_suffix(".tmp")
        for attempt in range(self.MAX_RETRIES):
            cmd = [
                "curl", "-sS", "-L",
                "--max-time", "90",
                "--retry", "2",
                "--retry-delay", "5",
                "--retry-all-errors",
                "-o", str(tmp),
                url,
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
                tmp.rename(dest)
                return
            if tmp.exists():
                tmp.unlink()
            wait = self.RETRY_DELAY * (attempt + 1)
            self.log.warning(
                f"  curl 失败 ({attempt + 1}/{self.MAX_RETRIES}) [{url}]: "
                f"{result.stderr.strip()}，{wait}s 后重试"
            )
            if attempt == self.MAX_RETRIES - 1:
                raise RuntimeError(f"KEGG 下载失败: {url}")
            time.sleep(wait)
