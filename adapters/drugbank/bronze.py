"""
DrugBank 铜层 Adapter

DrugBank — 全球最全面的药物信息数据库（加拿大阿尔伯塔大学维护）
网站：https://go.drugbank.com
学术许可申请：https://go.drugbank.com/releases/latest#academic

===========================================================================
数据访问方式
===========================================================================

DrugBank 提供两种批量下载方式（均需注册并获得学术许可）：

1. 手动下载（推荐首次使用）：
   - 登录 https://go.drugbank.com → Downloads → All Full Database (XML)
   - 将 drugbank_all_full_database.xml.zip 放入：
       data/raw/drugbank/<version_tag>/
   - 然后运行本脚本，铜层会自动解压

2. API Key 下载（可自动化）：
   - 在 DrugBank 账户页面生成 API Key
   - 设置环境变量 DRUGBANK_API_KEY=<your_key>
   - 或在 config/settings.py 中配置 DRUGBANK_API_KEY

===========================================================================
下载内容
===========================================================================

主文件（必须）：
    drugbank_all_full_database.xml   — 全量药物 XML（~1.2 GB，解压后 ~4 GB）
    drugbank_all_full_database.xml.zip — 原始压缩包（铜层保留）

可选补充文件（暂不下载，需要时可扩展）：
    drugbank_all_structures.sdf.zip  — 全量 2D 结构（SDF 格式）
    drugbank_all.fasta               — 生物技术药物蛋白序列

===========================================================================
DrugBank XML 结构要点
===========================================================================

根节点 <drugbank> 下每个 <drug> 元素代表一个药物条目：
    <drugbank-id primary="true">   主 ID（DBxxxxxx）
    <name>                          通用名
    <description>                   详细描述
    <cas-number>                    CAS 号
    <unii>                          FDA UNII
    <state>                         solid / liquid / gas
    <groups>                        approved / experimental / withdrawn / ...
    <indication>                    适应症文本（非结构化）
    <pharmacodynamics>              药效学描述
    <mechanism-of-action>           作用机制
    <metabolism>                    代谢途径文本
    <half-life>                     半衰期
    <protein-binding>               蛋白结合率
    <synonyms>                      别名列表
    <international-brands>          国际商品名
    <categories>                    治疗类别（含 MeSH）
    <external-identifiers>          跨库 ID（ChEMBL/PubChem/UniProt 等）
    <calculated-properties>         计算性质（logP/MW/pKa 等）
    <experimental-properties>       实验性质
    <drug-interactions>             DDI（与其他 DrugBank ID 的相互作用）
    <targets>                       药物靶点（含 UniProt）
    <enzymes>                       代谢酶（CYP450 等）
    <transporters>                  转运体
    <carriers>                      载体蛋白
    <pathways>                      代谢/信号通路（含 KEGG）

===========================================================================
幂等性
===========================================================================

- 铜层目录已有 .xml 文件时直接跳过，不重复下载/解压
- 使用 meta.json 记录版本、MD5、下载时间
"""
import os
import zipfile
import logging
from pathlib import Path
from typing import Optional

import requests

from core.base_bronze import BaseBronze

# DrugBank 下载 API（需要 API Key，Bearer token）
_DOWNLOAD_URL = "https://go.drugbank.com/releases/latest/downloads/all-full-database"
_STRUCTURES_URL = "https://go.drugbank.com/releases/latest/downloads/all-structures"

# 目标文件名（ZIP 解压后的 XML）
_XML_FILENAME = "drugbank_all_full_database.xml"
_ZIP_FILENAME = "drugbank_all_full_database.xml.zip"


class DrugBankBronze(BaseBronze):
    """
    DrugBank 铜层：管理 XML 压缩包的下载与解压。

    目录结构：
        data/raw/drugbank/<version_tag>/
            drugbank_all_full_database.xml.zip   — 原始压缩包（保留）
            drugbank_all_full_database.xml        — 解压后的 XML（银层消费）
            meta.json                             — 版本/MD5/下载时间
    """

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str, force: bool = False) -> list[Path]:
        """
        执行铜层流水线，返回 [Path to .xml]。

        优先顺序：
          1. 已存在解压好的 .xml → 直接返回
          2. 已存在 .zip → 解压
          3. 有 API Key → 在线下载
          4. 都没有 → 打印手动下载指引，抛出异常
        """
        folder = self.raw_dir / "drugbank" / version_tag
        folder.mkdir(parents=True, exist_ok=True)

        xml_path = folder / _XML_FILENAME
        zip_path = folder / _ZIP_FILENAME
        meta_path = folder / "meta.json"

        # ── 步骤 1：已有解压好的 XML ──────────────────────────────────────
        if xml_path.exists() and xml_path.stat().st_size > 0 and not force:
            self.log.info(
                f"铜层 [DrugBank] {xml_path.name} 已存在 "
                f"({xml_path.stat().st_size / 1e9:.2f} GB)，跳过下载/解压。"
            )
            return [xml_path]

        # ── 步骤 2：已有 ZIP，直接解压 ───────────────────────────────────
        if zip_path.exists() and zip_path.stat().st_size > 0:
            self.log.info(f"铜层 [DrugBank] 找到 {zip_path.name}，开始解压...")
            self._extract(zip_path, folder)
            self._write_meta_record(meta_path, version_tag, zip_path, xml_path, source="local_zip")
            return [xml_path]

        # ── 步骤 3：尝试 API Key 下载 ────────────────────────────────────
        api_key = self._get_api_key()
        if api_key:
            self.log.info("铜层 [DrugBank] 使用 API Key 开始下载（~1.2 GB）...")
            self._download_with_key(api_key, zip_path)
            self.log.info("铜层 [DrugBank] 下载完成，开始解压...")
            self._extract(zip_path, folder)
            self._write_meta_record(meta_path, version_tag, zip_path, xml_path, source="api_key")
            return [xml_path]

        # ── 步骤 4：无法自动下载，给出手动指引 ──────────────────────────
        self._print_manual_instructions(folder)
        raise FileNotFoundError(
            f"DrugBank XML 文件不存在，请按上述指引手动下载后重新运行。\n"
            f"期望路径：{zip_path} 或 {xml_path}"
        )

    # ------------------------------------------------------------------ #
    #  下载                                                                #
    # ------------------------------------------------------------------ #

    def _download_with_key(self, api_key: str, dest: Path):
        """使用 Bearer Token 下载 ZIP 文件。"""
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/zip",
        }
        try:
            with requests.get(_DOWNLOAD_URL, headers=headers, stream=True,
                              timeout=(30, 1800)) as r:
                r.raise_for_status()
                total = int(r.headers.get("Content-Length", 0))
                downloaded = 0
                tmp = dest.with_suffix(".tmp")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if total:
                                pct = downloaded / total * 100
                                self.log.debug(
                                    f"  下载进度：{downloaded / 1e6:.0f} MB / "
                                    f"{total / 1e6:.0f} MB ({pct:.1f}%)"
                                )
                tmp.rename(dest)
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 401:
                raise RuntimeError(
                    "DrugBank API Key 无效或已过期，请重新在 DrugBank 账户页面生成。"
                ) from e
            raise

    # ------------------------------------------------------------------ #
    #  解压                                                                #
    # ------------------------------------------------------------------ #

    def _extract(self, zip_path: Path, folder: Path):
        """解压 ZIP，提取 XML 文件。"""
        self.log.info(f"  解压 {zip_path.name}（可能需要几分钟）...")
        with zipfile.ZipFile(zip_path, "r") as zf:
            # DrugBank ZIP 内通常只有一个 .xml 文件
            xml_members = [m for m in zf.namelist() if m.endswith(".xml")]
            if not xml_members:
                raise RuntimeError(f"ZIP 文件中未找到 .xml 文件：{zf.namelist()}")

            # 统一重命名为标准文件名
            member = xml_members[0]
            self.log.info(f"  提取：{member} → {_XML_FILENAME}")
            dest_path = folder / _XML_FILENAME
            with zf.open(member) as src, open(dest_path, "wb") as dst:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    dst.write(chunk)

        self.log.info(
            f"  解压完成：{dest_path.stat().st_size / 1e9:.2f} GB"
        )

    # ------------------------------------------------------------------ #
    #  工具                                                                #
    # ------------------------------------------------------------------ #

    def _get_api_key(self) -> Optional[str]:
        """从环境变量读取 DrugBank API Key。"""
        key = os.environ.get("DRUGBANK_API_KEY", "").strip()
        return key if key else None

    def _write_meta_record(
        self, meta_path: Path, version_tag: str,
        zip_path: Path, xml_path: Path, source: str
    ):
        meta = self._read_meta(meta_path)
        meta.update({
            "version_tag": version_tag,
            "source": source,
            "download_date": self._now_iso(),
            "zip_file": zip_path.name,
            "zip_size_bytes": zip_path.stat().st_size if zip_path.exists() else 0,
            "xml_file": xml_path.name,
            "xml_size_bytes": xml_path.stat().st_size if xml_path.exists() else 0,
            "xml_md5": self._md5(xml_path) if xml_path.exists() else "",
        })
        self._write_meta(meta_path, meta)
        self.log.info(f"铜层 [DrugBank] meta.json 已写入：{meta_path}")

    def _print_manual_instructions(self, folder: Path):
        self.log.error(
            "\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "  DrugBank 需要学术许可才能下载完整数据库。\n"
            "  请按以下步骤操作：\n"
            "\n"
            "  1. 访问 https://go.drugbank.com/releases/latest#academic\n"
            "  2. 注册/登录，点击 'All Full Database (XML)' 下载\n"
            "  3. 将下载的文件（drugbank_all_full_database.xml.zip 或解压后的 .xml）\n"
            f"     放到：{folder}/\n"
            "  4. 重新运行 python run_drugbank.py\n"
            "\n"
            "  或设置环境变量 DRUGBANK_API_KEY=<your_api_key> 实现自动下载。\n"
            "  API Key 在 https://go.drugbank.com/api → 'Add new token' 获取。\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        )
