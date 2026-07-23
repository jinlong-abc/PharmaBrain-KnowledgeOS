"""
CovBinderInPDB 铜层 Adapter

CovBinderInPDB（NYU，J. Chem. Inf. Model. 2022）：
    7,375 个共价修饰记录，2,189 个独特共价小分子，3,555 个 PDB 共晶结构。
    涵盖 9 类靶点残基（Cys/Lys/Ser/Tyr/Asp/Glu/His/Met/Thr），以 Cys 最多。

数据来源：http://yzhang.hpc.nyu.edu/CovBinderInPDB/
下载文件：CovBinderInPDB_2022Q4.zip（约 11MB，store 压缩，无中央目录）
    ZIP 内含：
        CovBinderInPDB_2022Q4_AllRecords.csv  （主数据表，1.85MB）
        README.txt
        binder_sdf/*.sdf                       （2,189 个 SDF 结构，铜层保留 ZIP 原件即可）

注意：
    - 服务器在纽约大学 HPC，带宽有限（~20-30 KB/s），下载约 6-10 分钟
    - ZIP 用 store 压缩（无压缩），且中央目录不完整，无法用 Python zipfile 直接解压
    - 铜层使用自定义流式解压，直接从 local file header 读取 CSV/README，跳过 SDF
"""
from __future__ import annotations

import struct
import subprocess
from pathlib import Path
import logging

from core.base_bronze import BaseBronze

_DOWNLOAD_URL = (
    "http://yzhang.hpc.nyu.edu/CovBinderInPDB/CovBinderInPDB_2022Q4.zip"
)
_ZIP_FILENAME = "CovBinderInPDB_2022Q4.zip"

# 只解压这些文件（跳过 binder_sdf/*.sdf，节省时间和空间）
_EXTRACT_SUFFIXES = {".csv", ".txt"}


class CovBinderInPDBBronze(BaseBronze):
    """
    CovBinderInPDB 铜层：下载并解压 ZIP 文件。

    目录结构：
        raw/covbinderinpdb/{version}/
            CovBinderInPDB_2022Q4.zip              （原始 ZIP，含 SDF 结构文件）
            CovBinderInPDB_2022Q4_AllRecords.csv   （主数据表）
            README.txt
            meta.json
    """

    def run(self, version_tag: str, force: bool = False) -> list[Path]:
        folder = self.raw_dir / "covbinderinpdb" / version_tag
        folder.mkdir(parents=True, exist_ok=True)

        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        zip_dest = folder / _ZIP_FILENAME
        saved: list[Path] = []

        # ── 检查幂等 ─────────────────────────────────────────────── #
        existing_csvs = list(folder.glob("*.csv"))
        if existing_csvs and not force:
            self.log.info(
                f"  [跳过] 铜层数据已存在（{len(existing_csvs)} 个 CSV 文件）"
            )
            return existing_csvs

        # ── 下载 ZIP ──────────────────────────────────────────────── #
        if not zip_dest.exists() or force:
            self.log.info(f"  下载 {_ZIP_FILENAME}（~11MB，带宽有限约 6-10 分钟）")
            self._wget_download(zip_dest)
        else:
            self.log.info(f"  [跳过] ZIP 已存在，直接解压")

        if not zip_dest.exists():
            self.log.error(f"  ✗ ZIP 文件不存在：{zip_dest}")
            return []

        # ── 解压（自定义，跳过 SDF）────────────────────────────────── #
        self.log.info(f"  解压 {_ZIP_FILENAME}（仅 CSV/TXT，跳过 SDF）…")
        saved = self._extract_store_zip(zip_dest, folder, force)

        # ── 写 meta ───────────────────────────────────────────────── #
        meta[_ZIP_FILENAME] = {
            "url": _DOWNLOAD_URL,
            "size": zip_dest.stat().st_size,
            "downloaded_at": self._now_iso(),
            "files_extracted": [p.name for p in saved],
        }
        self._write_meta(meta_path, meta)
        self.log.info(
            f"铜层 [CovBinderInPDB] 完成：{len(saved)} 个文件，路径 {folder}"
        )
        return saved

    def _extract_store_zip(
        self, zip_path: Path, dest_dir: Path, force: bool
    ) -> list[Path]:
        """
        从 store-压缩（method=0）ZIP 直接读取 local file header，提取 CSV/TXT 文件。
        不依赖中央目录（解决 zipfile.BadZipFile 问题）。
        """
        data = zip_path.read_bytes()
        offset = 0
        extracted: list[Path] = []

        while offset < len(data) - 30:
            if data[offset:offset+4] != b'PK\x03\x04':
                break

            comp_method = struct.unpack_from('<H', data, offset + 8)[0]
            comp_size   = struct.unpack_from('<I', data, offset + 18)[0]
            fname_len   = struct.unpack_from('<H', data, offset + 26)[0]
            extra_len   = struct.unpack_from('<H', data, offset + 28)[0]
            fname       = data[offset+30:offset+30+fname_len].decode('utf-8', errors='replace')
            data_start  = offset + 30 + fname_len + extra_len

            # 移动到下一个 local file header
            offset = data_start + comp_size

            # 跳过 SDF 和其他非 CSV/TXT 文件
            suffix = Path(fname).suffix.lower()
            if suffix not in _EXTRACT_SUFFIXES:
                continue

            if comp_method != 0:
                self.log.warning(f"  [跳过] {fname}（压缩方式 {comp_method}，只支持 store）")
                continue

            out_path = dest_dir / Path(fname).name   # 展平目录
            if out_path.exists() and not force:
                extracted.append(out_path)
                continue

            file_data = data[data_start:data_start+comp_size]
            out_path.write_bytes(file_data)
            extracted.append(out_path)
            self.log.info(f"  ✓ {Path(fname).name}（{comp_size:,} bytes）")

        return extracted

    def _wget_download(self, dest: Path) -> None:
        """使用 wget 断点续传下载，最多重试 5 次。"""
        cmd = [
            "wget",
            "--continue",           # 断点续传
            "--timeout=120",        # 连接超时 120s
            "--tries=5",            # 最多重试 5 次
            "--wait=5",             # 重试间隔 5s
            "--no-verbose",
            "-O", str(dest),
            _DOWNLOAD_URL,
        ]
        self.log.info(f"  执行：{' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=False)
        if result.returncode != 0:
            raise RuntimeError(f"wget 下载失败，返回码 {result.returncode}")
