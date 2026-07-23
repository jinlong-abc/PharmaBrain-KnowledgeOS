"""
UniProt 铜层 Adapter

数据源：UniProt REST API /stream 端点（人类全量蛋白，SwissProt + TrEMBL，约 8 万条）
策略：一次性下载单个 uniprot_human.json.gz，不分页
传输：curl 子进程（规避 Python SSL 兼容问题）
幂等：文件已存在且 meta.json 有 md5 时直接跳过

银层过滤：reviewed/unreviewed 筛选在 silver.py 里按需决定，铜层只保证原始数据完整
"""
import subprocess
import time
from pathlib import Path
import logging

from core.base_bronze import BaseBronze

# /stream 端点：一次性返回全部结果，无需分页
# query 只限定指定物种 proteome，不加 reviewed:true，让银层自己决定要哪些
_PROTEOME_IDS = {
    "human": "UP000005640",   # Homo sapiens
    "mouse": "UP000000589",   # Mus musculus
}

def _stream_url(proteome_id: str) -> str:
    return (
        "https://rest.uniprot.org/uniprotkb/stream"
        f"?query=(proteome:{proteome_id})"
        "&format=json"
        "&compressed=true"
    )


class UniProtBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str, species: str = "human") -> list[Path]:
        """
        species: "human"（默认）或 "mouse"
        返回下载后的文件路径列表，可直接传给 UniProtSilver.run()
        """
        if species not in _PROTEOME_IDS:
            raise ValueError(f"不支持的物种：{species}，可选：{list(_PROTEOME_IDS)}")

        proteome_id = _PROTEOME_IDS[species]
        url = _stream_url(proteome_id)

        folder = self.raw_dir / "uniprot" / version_tag
        folder.mkdir(parents=True, exist_ok=True)

        dest = folder / f"uniprot_{species}.json.gz"
        meta_path = folder / f"meta_{species}.json"

        # 幂等检查：文件存在且 meta 完整则跳过
        meta = self._read_meta(meta_path)
        if dest.exists() and dest.stat().st_size > 0 and meta.get("md5"):
            self.log.info(
                f"铜层 [UniProt/{species}] 已有完整文件（{dest.stat().st_size / 1e6:.1f} MB），跳过下载。"
            )
            return [dest]

        # 下载
        self.log.info(f"铜层 [UniProt/{species}] 开始下载（proteome:{proteome_id}，预计 ~80 MB）...")
        self._fetch(dest, url)

        # MD5 校验 + meta
        self.log.info(f"铜层 [UniProt/{species}] 计算 MD5...")
        md5 = self._md5(dest)
        self._write_meta(meta_path, {
            "version_tag": version_tag,
            "species": species,
            "proteome_id": proteome_id,
            "download_date": self._now_iso(),
            "source_url": url,
            "file_name": dest.name,
            "file_size_bytes": dest.stat().st_size,
            "md5": md5,
        })
        self.log.info(
            f"铜层 [UniProt/{species}] 完成：{dest.stat().st_size / 1e6:.1f} MB，MD5={md5[:8]}..."
        )
        return [dest]

    def _fetch(self, dest: Path, url: str):
        """下载到临时文件，成功后原子重命名。失败时重试 MAX_RETRIES 次。"""
        tmp = dest.with_suffix(".tmp")

        for attempt in range(self.MAX_RETRIES):
            cmd = [
                "curl", "-L",
                "--max-time", "1800",    # 大文件给足 30 分钟
                "--retry", "2",
                "--retry-delay", "10",
                "--retry-all-errors",
                "--progress-bar",        # 进度条直接输出到终端
                "-o", str(tmp),
                url,
            ]
            # 不 capture_output，让进度条实时可见
            result = subprocess.run(cmd)

            if result.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
                tmp.rename(dest)
                return

            if tmp.exists():
                tmp.unlink()

            wait = self.RETRY_DELAY * (attempt + 1)
            self.log.warning(f"  下载失败 ({attempt + 1}/{self.MAX_RETRIES})，{wait}s 后重试...")
            if attempt == self.MAX_RETRIES - 1:
                raise RuntimeError("UniProt 下载失败，已达最大重试次数。")
            time.sleep(wait)
