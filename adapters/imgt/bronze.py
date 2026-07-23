"""
IMGT 铜层 Adapter

IMGT (International ImMunoGeneTics Information System) — 法国蒙彼利埃大学
是免疫球蛋白/TCR 胚系基因的国际权威数据库，CDR 编号的全球标准。

数据来源：IMGT V-QUEST 参考序列数据集
    https://www.imgt.org/download/V-QUEST/IMGT_V-QUEST_reference_directory/Homo_sapiens/IG/

下载文件（全部必下，Homo sapiens，合计约 305 KB）：

    IGHV.fasta（~187 KB）  重链可变区   ~274 个等位基因（含 F/P/ORF）
    IGHD.fasta（~5 KB）    重链多样性区  ~37 个等位基因（CDR-H3 序列多样性来源）
    IGHJ.fasta（~2 KB）    重链连接区   ~13 个等位基因
    IGKV.fasta（~55 KB）   κ 轻链可变区  ~76 个等位基因
    IGKJ.fasta（~1.2 KB）  κ 轻链连接区  ~5 个等位基因
    IGLV.fasta（~54 KB）   λ 轻链可变区  ~73 个等位基因
    IGLJ.fasta（~1.3 KB）  λ 轻链连接区  ~7 个等位基因

冗余下载策略（为什么每个文件都下）：
    ① V 基因（IGHV/IGKV/IGLV）：ANARCI CDR 注释的核心参考，必须有
    ② D 基因（IGHD）：CDR-H3 来自 V-D-J 重组，D 基因序列用于 CDR-H3 长度分析
    ③ J 基因（IGHJ/IGKJ/IGLJ）：J 基因框架区 4（FR4）决定 CDR-H3/L3 末端
    ④ 铜层全量保留：未来 gold 层调用 ANARCI 时可直接读本地文件，无需重新下载

不下载：
    恒定区（IGHC/IGKC/IGLC）：Fc/Fab 工程不需要胚系恒定区序列
    小鼠/兔/骆驼等物种：当前只做人类治疗抗体分析
    TCR 基因（TRxV/TRxD/TRxJ）：T 细胞受体，不在抗体建模范围
    配对序列（OAS 风格）：OAS 不入库，ANARCI 直接用 V-QUEST 参考序列

FASTA 头行格式（IMGT V-QUEST 标准）：
    >GenBank_acc|allele_name|species|functional|region|coordinates|length_nt|...
    示例：>M99641|IGHV1-2*01|Homo sapiens|F|V-REGION|1..296|296 nt|...

    功能性代码：
        F   = Functional（功能性等位基因）
        P   = Pseudogene（假基因，不产生功能蛋白）
        ORF = Open Reading Frame（开放阅读框，可翻译但与已知等位基因不同）
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE_URL = (
    "https://www.imgt.org/download/V-QUEST/"
    "IMGT_V-QUEST_reference_directory/Homo_sapiens/IG/"
)

# (filename, description, min_size_bytes)
_SOURCES = [
    ("IGHV.fasta", "重链 V 基因 (~187KB)",  10_000),
    ("IGHD.fasta", "重链 D 基因 (~5KB)",     1_000),
    ("IGHJ.fasta", "重链 J 基因 (~2KB)",       500),
    ("IGKV.fasta", "κ 轻链 V 基因 (~55KB)", 10_000),
    ("IGKJ.fasta", "κ 轻链 J 基因 (~1KB)",     300),
    ("IGLV.fasta", "λ 轻链 V 基因 (~54KB)", 10_000),
    ("IGLJ.fasta", "λ 轻链 J 基因 (~1KB)",     300),
]


class IMGTBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "imgt" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for fname, desc, min_size in _SOURCES:
            dest = folder / fname

            if dest.exists() and dest.stat().st_size >= min_size:
                self.log.info(f"铜层 [IMGT] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            url = _BASE_URL + fname
            self.log.info(f"铜层 [IMGT] 下载 {desc}  →  {fname}")

            ok = False
            try:
                self._download_stream(url, dest, timeout=(30, 120))
                ok = True
            except Exception as e:
                self.log.warning(f"  requests 失败，尝试 curl: {e}")
                try:
                    self._curl_download(url, dest)
                    ok = True
                except Exception as e2:
                    self.log.error(f"  [IMGT] {fname} 下载失败: {e2}")

            if not ok or not dest.exists():
                if dest.exists():
                    dest.unlink()
                self.log.error(f"  [IMGT] {fname} 是必要文件，终止。")
                return downloaded

            actual_size = dest.stat().st_size
            if actual_size < min_size:
                self.log.error(
                    f"  [IMGT] {fname} 过小（{actual_size} bytes < {min_size}），"
                    "可能是错误页面，删除。"
                )
                dest.unlink()
                return downloaded

            md5 = self._md5(dest)
            meta[fname] = {"url": url, "md5": md5, "size_bytes": actual_size}
            meta_updated = True
            self.log.info(f"  完成：{actual_size/1e3:.1f} KB，md5={md5[:8]}...")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"]   = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [IMGT] 完成：{len(downloaded)}/{len(_SOURCES)} 个文件")
        return downloaded
