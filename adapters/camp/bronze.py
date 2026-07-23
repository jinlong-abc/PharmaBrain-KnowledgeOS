"""
CAMP (CAMPR4) 铜层 Adapter

CAMP（Collection of Anti-Microbial Peptides，CAMPR4，NIRRH Mumbai）：
    ~12,475 条抗菌肽序列，含天然 + 合成 AMP，有 MIC 和溶血浓度数据。

数据来源：http://camp.bicnirrh.res.in/
获取策略：
    1. 从列表页（seqDb.php?page=0..N）提取所有 CAMPSQ ID
    2. 对每个 ID 爬取详情页（seqDisp.php?id=CAMPSQ{n}），保存 HTML
    3. 服务器响应慢（~4 sec/req），用 ThreadPoolExecutor（并发 5）加速
    4. 支持断点续传（已存在的 HTML 文件跳过）

目录结构：
    raw/camp/{version}/
        pages/          列表页 HTML（page_0000.html, page_0001.html, ...）
        records/        详情页 HTML（CAMPSQ12088.html, ...）
        manifest.json   {id: status}
        meta.json
"""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE_URL = "http://camp.bicnirrh.res.in"
_LIST_URL  = _BASE_URL + "/seqDb.php?page={page}"
_DETAIL_URL = _BASE_URL + "/seqDisp.php?id={camp_id}"

_MAX_WORKERS = 5       # 并发线程数（服务器较慢，不要太高）
_TIMEOUT = 15          # 每次请求超时（秒）
_RETRY = 3             # 每次重试次数
_DELAY = 0.2           # 同一线程请求间隔（秒）
_MAX_SEQ_ID = 12500    # CAMPSQ ID 枚举上限（约 12,475 条记录）


def _fetch(url: str, timeout: int = _TIMEOUT, retry: int = _RETRY) -> str | None:
    """带重试的 HTTP GET，返回 HTML 字符串或 None。"""
    for attempt in range(retry):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception:
            if attempt < retry - 1:
                time.sleep(1 * (attempt + 1))
    return None


def _extract_ids_from_list(html: str) -> list[str]:
    """从列表页 HTML 提取 CAMPSQ ID 列表（去重）。"""
    return list(dict.fromkeys(re.findall(r"seqDisp\.php\?id=(CAMPSQ\d+)", html)))


def _get_max_page(html: str) -> int:
    """从列表页提取最大页码。"""
    pages = re.findall(r"seqDb\.php\?page=(\d+)", html)
    return max((int(p) for p in pages), default=0)


class CAMPBronze(BaseBronze):

    def run(self, version_tag: str, force: bool = False) -> list[Path]:
        folder    = self.raw_dir / "camp" / version_tag
        pages_dir  = folder / "pages"
        records_dir = folder / "records"
        folder.mkdir(parents=True, exist_ok=True)
        pages_dir.mkdir(exist_ok=True)
        records_dir.mkdir(exist_ok=True)

        meta_path     = folder / "meta.json"
        manifest_path = folder / "manifest.json"
        meta          = self._read_meta(meta_path)
        manifest      = self._read_manifest(manifest_path)

        # ── Phase 1：收集所有 CAMPSQ ID ──────────────────────────── #
        all_ids = self._collect_ids(pages_dir, manifest_path, manifest, force)
        self.log.info(f"  共发现 {len(all_ids)} 个 CAMP ID")

        # ── Phase 2：爬取详情页 ──────────────────────────────────── #
        pending = [
            cid for cid in all_ids
            if force or manifest.get(cid) != "ok"
        ]
        self.log.info(
            f"  待抓取：{len(pending)} / {len(all_ids)}（已完成 {len(all_ids)-len(pending)}）"
        )

        saved = self._fetch_records(records_dir, pending, manifest, manifest_path)

        # ── 写 meta ───────────────────────────────────────────────── #
        done = sum(1 for v in manifest.values() if v == "ok")
        meta["version_tag"] = version_tag
        meta["total_ids"] = len(all_ids)
        meta["completed"] = done
        meta["downloaded_at"] = self._now_iso()
        self._write_meta(meta_path, meta)

        self.log.info(
            f"铜层 [CAMP] 完成：{done}/{len(all_ids)} 条记录，路径 {folder}"
        )
        return saved

    # ------------------------------------------------------------------ #
    # Phase 1：收集 ID                                                     #
    # ------------------------------------------------------------------ #

    def _collect_ids(
        self,
        pages_dir: Path,
        manifest_path: Path,
        manifest: dict,
        force: bool,
    ) -> list[str]:
        """
        生成 CAMPSQ ID 列表。

        CAMP 服务器的列表页分页需要 Session Cookie，直接 GET 只能拿到第 0 页。
        因此改用顺序枚举策略：生成 CAMPSQ1 ~ CAMPSQ_MAX_ID 的完整 ID 列表，
        铜层 Phase 2 会跳过无效 ID（HTTP 响应 < 500 bytes）。

        manifest 中已有的 ID（断点续传）优先使用，避免重复枚举。
        """
        # 从 page 0 中提取已知 ID（最新 25 条）
        page0_path = pages_dir / "page_0000.html"
        if not page0_path.exists() or force:
            html0 = _fetch(_LIST_URL.format(page=0))
            if html0:
                page0_path.write_text(html0, encoding="utf-8")
        else:
            html0 = page0_path.read_text(encoding="utf-8")

        known_ids: dict[str, None] = {}
        if html0:
            for cid in _extract_ids_from_list(html0):
                known_ids[cid] = None

        # 断点续传：manifest 中已有的 ID 保留
        for cid in manifest.keys():
            known_ids[cid] = None

        # 顺序枚举 CAMPSQ1 ~ _MAX_SEQ_ID
        for n in range(1, _MAX_SEQ_ID + 1):
            known_ids[f"CAMPSQ{n}"] = None

        self.log.info(f"  枚举 ID 范围：CAMPSQ1 ~ CAMPSQ{_MAX_SEQ_ID}，共 {len(known_ids)} 个候选")
        return list(known_ids.keys())

    # ------------------------------------------------------------------ #
    # Phase 2：爬取详情页                                                  #
    # ------------------------------------------------------------------ #

    def _fetch_records(
        self,
        records_dir: Path,
        pending: list[str],
        manifest: dict,
        manifest_path: Path,
    ) -> list[Path]:
        saved: list[Path] = []

        def fetch_record(camp_id: str) -> tuple[str, Path | None]:
            url = _DETAIL_URL.format(camp_id=camp_id)
            html = _fetch(url)
            time.sleep(_DELAY)
            if html and len(html) > 500:
                path = records_dir / f"{camp_id}.html"
                path.write_text(html, encoding="utf-8")
                return camp_id, path
            return camp_id, None

        done = 0
        checkpoint_every = 200

        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            futures = {pool.submit(fetch_record, cid): cid for cid in pending}
            for fut in as_completed(futures):
                camp_id, path = fut.result()
                if path:
                    manifest[camp_id] = "ok"
                    saved.append(path)
                else:
                    manifest[camp_id] = "error"
                done += 1
                if done % checkpoint_every == 0:
                    self._write_manifest(manifest_path, manifest)
                    ok = sum(1 for v in manifest.values() if v == "ok")
                    self.log.info(f"  进度：{done}/{len(pending)}（成功 {ok}）")

        self._write_manifest(manifest_path, manifest)
        return saved

    # ------------------------------------------------------------------ #
    # Manifest 工具                                                        #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _read_manifest(path: Path) -> dict:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    @staticmethod
    def _write_manifest(path: Path, manifest: dict) -> None:
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
