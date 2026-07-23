"""
ChEMBL 铜层 Adapter

下载策略：
  从 EMBL-EBI FTP 下载 ChEMBL SQLite 版本（~5 GB tar.gz），解压得到 .db 文件。
  使用 SQLite 版而非 MySQL dump，原因：无需 MySQL 服务，可直接用 sqlite3 查询。

文件结构：
  data/raw/chembl/<version>/
    chembl_<N>_sqlite.tar.gz   — 原始压缩包（铜层保留，不可修改）
    chembl_<N>.db              — 解压后的 SQLite 数据库（银层消费此文件）
    meta.json                  — 版本、MD5、下载时间

铜层职责：
  - 下载并保存原始文件（幂等：已有则跳过）
  - 解压 .tar.gz（幂等：.db 已存在则跳过）
  - 计算并记录 MD5
"""
import os
import tarfile
from pathlib import Path
import logging

from core.base_bronze import BaseBronze

# ChEMBL FTP 根路径，版本号用 {N} 占位
_FTP_BASE = "https://ftp.ebi.ac.uk/pub/databases/chembl/ChEMBLdb/releases"


class ChEMBLBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        """
        version_tag 示例：'2026_03'（对应目录名），同时需要 chembl_version 参数。
        约定：data/raw/chembl/<version_tag>/ 目录下如果有 chembl_*.db 就直接用，
        否则从 FTP 下载并解压。

        返回：[Path to chembl_<N>.db]
        """
        folder = self.raw_dir / "chembl" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        # 自动检测已有的 .db 文件（支持任意版本号）
        db_files = sorted(folder.glob("chembl_*.db"))
        if db_files:
            db_path = db_files[0]
            self.log.info(f"铜层 [ChEMBL] {db_path.name} 已存在，跳过下载/解压。")
            return [db_path]

        # 推断 ChEMBL 版本号（从现有 tar.gz 或默认猜测）
        tar_files = sorted(folder.glob("chembl_*_sqlite.tar.gz"))
        if tar_files:
            tar_path = tar_files[0]
            self.log.info(f"铜层 [ChEMBL] 找到已下载的 {tar_path.name}，直接解压...")
        else:
            # 默认尝试 chembl_34（最稳定的已发布版本）
            chembl_ver = meta.get("chembl_version", "34")
            tar_name = f"chembl_{chembl_ver}_sqlite.tar.gz"
            tar_path = folder / tar_name
            url = f"{_FTP_BASE}/chembl_{chembl_ver}/{tar_name}"

            self.log.info(f"铜层 [ChEMBL] 下载 {tar_name}（约 5 GB，需要较长时间）...")
            self.log.info(f"  URL: {url}")
            self._download_stream(url, tar_path, timeout=(60, 3600))

            md5 = self._md5(tar_path)
            meta["chembl_version"] = chembl_ver
            meta["tar_file"] = tar_name
            meta["md5"] = md5
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)
            self.log.info(f"  下载完成，MD5={md5}")

        # 解压
        db_path = self._extract(tar_path, folder)

        meta["db_file"] = db_path.name
        meta["db_size_bytes"] = db_path.stat().st_size
        self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [ChEMBL] 完成：{db_path.name}（{db_path.stat().st_size / 1e9:.2f} GB）")
        return [db_path]

    def _extract(self, tar_path: Path, dest_dir: Path) -> Path:
        """
        解压 tar.gz，找到里面的 .db 文件并移动到 dest_dir 根目录。
        ChEMBL 压缩包结构：chembl_34_sqlite/chembl_34.db
        """
        self.log.info(f"铜层 [ChEMBL] 解压 {tar_path.name}...")

        with tarfile.open(tar_path, "r:gz") as tf:
            # 找出所有 .db 成员
            db_members = [m for m in tf.getmembers() if m.name.endswith(".db")]
            if not db_members:
                raise RuntimeError(f"压缩包 {tar_path.name} 中未找到 .db 文件")

            member = db_members[0]
            db_filename = Path(member.name).name  # 只取文件名，丢掉子目录
            dest_db = dest_dir / db_filename

            self.log.info(f"  提取 {member.name} → {dest_db.name}...")

            # 流式提取，避免内存占用过大
            src = tf.extractfile(member)
            if src is None:
                raise RuntimeError(f"无法读取压缩包成员 {member.name}")

            tmp = dest_db.with_suffix(".tmp")
            with open(tmp, "wb") as out:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
            tmp.rename(dest_db)

        self.log.info(f"  解压完成：{dest_db.name}")
        return dest_db
