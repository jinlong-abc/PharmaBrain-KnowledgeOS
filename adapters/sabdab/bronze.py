"""
SAbDab 铜层 Adapter

SAbDab (Structural Antibody Database) — 牛津大学 OPIG 组
收录 PDB 中所有已注释的抗体结构（不限于治疗性），是全球最全的抗体结构索引。

与 Thera-SAbDab 的定位差异：
    Thera-SAbDab = 治疗性抗体药物子集（~1133 个药物抗体，含序列/临床信息）
    SAbDab       = PDB 全量抗体结构（~10,566 个 PDB，含分辨率/抗原类型/亲和力）
    交集：Thera-SAbDab 中约 442 个治疗抗体在 SAbDab 里有对应晶体结构。

铜层文件：

    sabdab_summary_all.tsv（必下，~8MB）
        来源：https://opig.stats.ox.ac.uk/webapps/sabdab-sabpred/sabdab/summary/all/
        格式：TSV，每行一个 (pdb, Hchain, Lchain) 链对，共 20,777 行
        字段：pdb / Hchain / Lchain / antigen_chain / antigen_type / antigen_name /
              antigen_species / antigen_het_name / short_header / date / compound /
              organism / heavy_species / light_species / resolution / method /
              r_free / r_factor / scfv / engineered / heavy_subclass / light_subclass /
              light_ctype / affinity / delta_g / affinity_method / temperature / pmid
        冗余理由：
          ① Thera-SAbDab 铜层已下载此文件，SAbDab bronze 优先复用，避免重复下载
          ② 即便没有 Thera-SAbDab，此文件独立有效（SAbDab 独立数据库）
          ③ 铜层永久保留，未来银层增加过滤/字段时直接从原始 TSV 重解析

不下载：
    个别结构 mmCIF/PDB 文件：pdb.db 铜/银层负责；SAbDab 只做注释索引
    per-PDB 序列 FASTA：SAbDab 无批量序列导出，序列由 IMGT+ANARCI 计算
    CDR 注释文件：由 ANARCI 工具在 gold 层计算，无需单独存储
    SAbDab REST API：实时查询 API 不适合批量入库，用 summary TSV 足够

复用策略：
    1. 检查 therasabdab/{version_tag}/sabdab_summary_all.tsv 是否已存在且有效
    2. 若有效：shutil.copy2 到本目录（硬拷贝比符号链接更安全，避免跨目录删除影响）
    3. 若无效：从 SAbDab 官网重新下载
"""
import logging
import shutil
from pathlib import Path

from core.base_bronze import BaseBronze

_SABDAB_SUMMARY_URL = (
    "https://opig.stats.ox.ac.uk"
    "/webapps/sabdab-sabpred/sabdab/summary/all/"
)

_SUMMARY_FILENAME = "sabdab_summary_all.tsv"
_SUMMARY_MIN_SIZE = 1_000_000  # 1MB，正常文件约 8MB


class SAbDabBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "sabdab" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        dest = folder / _SUMMARY_FILENAME

        # ── 已存在且有效，跳过 ──────────────────────────────────────────
        if dest.exists() and dest.stat().st_size > _SUMMARY_MIN_SIZE:
            self.log.info(f"铜层 [SAbDab] {_SUMMARY_FILENAME} 已存在，跳过。")
            return [dest]

        # ── 优先从 Thera-SAbDab 目录复用 ───────────────────────────────
        therasabdab_copy = (
            self.raw_dir / "therasabdab" / version_tag / _SUMMARY_FILENAME
        )
        if therasabdab_copy.exists() and therasabdab_copy.stat().st_size > _SUMMARY_MIN_SIZE:
            self.log.info(
                f"铜层 [SAbDab] 从 therasabdab/{version_tag}/ 复用 {_SUMMARY_FILENAME}"
            )
            shutil.copy2(therasabdab_copy, dest)
        else:
            # ── 直接从 SAbDab 官网下载 ──────────────────────────────────
            self.log.info(
                f"铜层 [SAbDab] 下载 SAbDab 全量结构摘要（~8MB）..."
            )
            self.log.info(f"  URL: {_SABDAB_SUMMARY_URL}")
            ok = False
            try:
                self._download_stream(_SABDAB_SUMMARY_URL, dest, timeout=(30, 600))
                ok = True
            except Exception as e:
                self.log.warning(f"  requests 失败，尝试 curl: {e}")
                try:
                    self._curl_download(_SABDAB_SUMMARY_URL, dest)
                    ok = True
                except Exception as e2:
                    self.log.error(f"  [SAbDab] 下载失败: {e2}")

            if not ok or not dest.exists():
                if dest.exists():
                    dest.unlink()
                self.log.error("[SAbDab] 必要文件下载失败，终止。")
                return []

            if dest.stat().st_size < _SUMMARY_MIN_SIZE:
                self.log.error(
                    f"  [SAbDab] 文件过小（{dest.stat().st_size/1e3:.1f} KB），"
                    f"可能是错误页面，删除。"
                )
                dest.unlink()
                return []

        size = dest.stat().st_size
        md5  = self._md5(dest)
        meta[_SUMMARY_FILENAME] = {
            "url":        _SABDAB_SUMMARY_URL,
            "md5":        md5,
            "size_bytes": size,
        }
        meta["version_tag"]   = version_tag
        meta["download_date"] = self._now_iso()
        self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [SAbDab] 完成：{size/1e6:.1f} MB，md5={md5[:8]}...")
        return [dest]
