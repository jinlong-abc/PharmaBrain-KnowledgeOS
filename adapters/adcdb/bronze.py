"""
ADCdb 铜层 Adapter

ADCdb (Antibody-Drug Conjugate Database) — 浙江大学计算机辅助药物设计团队
收录 ADC、抗体、载药（payload）、连接子（linker）、抗原靶点的综合数据库。

网站：https://adcdb.idrblab.net
数据访问方式：网页爬取（Drupal 8 SPA，无静态文件下载，无公开 API）

===========================================================================
下载内容（按实体类型保存 HTML 页面）
===========================================================================

下载：
    adc/{ID}.html          ADC 综合记录（名称/状态/DAR/组分 ID/活性数据）
    antibody/{ID}.html     抗体详情（序列/类型/靶点/外部 ID）
    payload/{ID}.html      载药详情（化学结构/MOA/理化性质/外部 ID）
    linker/{ID}.html       连接子详情（类型/可裂解性/结构/外部 ID）
    antigen/{ID}.html      抗体靶点详情（基因名/UniProt/链接的全部 ADC）
    payload_target/{ID}.html  载药靶点详情（MOA 靶点/基因名/链接的全部 ADC）
    manifest.json          所有已发现实体 ID 及最后抓取时间

不下载：
    SDF 结构文件（/sites/files/Payload_3D/{ID}.sdf 等）
        → 结构数据通过 PubChem CID 从 pubchem.db 获取，避免冗余存储
    临床试验全文
        → 临床数据通过 NCT 编号关联 clinicaltrials.db
    图片文件（linker 2D/3D PNG）
        → 铜层原则：只存文本信息，图形资产按需从原网站获取

===========================================================================
发现策略（如何枚举全部 ADC）
===========================================================================

ADCdb 是 SPA，没有列表 API。采用"种子 + 图遍历"方式：

1. 硬编码种子：~14 个已上市 ADC 的 ID（文献已知，稳定不变）
2. AJAX 发现（可选）：
       POST /system/ajax（Drupal 表单 AJAX）→ 获取各状态下全部 ADC 名称
       再通过 /search/result/search-adc-by-adc-pair?a=STATUS&b=NAME 获取 ADC ID
3. 图遍历：
       ADC 详情页 → 抗原 ID → 抗原详情页（列出该靶点全部 ADC）
       → 新 ADC ID 入队 → 循环直至收敛
4. 每个新发现的 ADC 同时触发：抗体/载药/连接子/载药靶点详情页的抓取

SSL 策略：
    adcdb.idrblab.net 的 TLS 证书链不完整。
    requests 先以 verify=True 尝试；若 SSL 失败，切换 curl --tlsv1.2 -k。

幂等性：
    manifest.json 记录每个实体 ID 的最后抓取时间。
    已抓取的文件默认跳过（--force 强制重抓）。
    版本标签用于目录隔离，允许追踪版本差异。

===========================================================================
ID 格式（ADCdb 内部 ID）
===========================================================================

    ADC              : DRG0XXXXX  （7 位大写字母数字）
    Antibody         : ANI0XXXXX
    Antigen          : TAR0XXXXX
    Payload          : PAY0XXXXX
    Linker           : LIN0XXXXX
    Payload Target   : PATR0XXXXX （注意：PATR0，比其他多一字符）

===========================================================================
跨库索引映射（预告）
===========================================================================

    payloads.pubchem_cid     → pubchem.db compounds
    payloads.inchikey        → pubchem.db / chembl.db
    antigens.uniprot_id      → uniprot.db proteins
    antigens.gene_name       → kegg.db / string.db
    antibodies.heavy_chain   → gold 层 ANARCI 注释 → imgt.db germline_genes
    adc_indications.indication → ontology.db (DOID/MeSH)
    adc_bioactivities.nct_number → clinicaltrials.db studies
"""
import json
import logging
import re
import subprocess
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

import requests

from core.base_bronze import BaseBronze

# ─── 网站根 URL ──────────────────────────────────────────────────────────────
_BASE_URL = "https://adcdb.idrblab.net"
_SEARCH_URL = f"{_BASE_URL}/search/result/search-adc-by-adc-pair"

# ─── 状态类别（网站 a 参数的全部合法值） ───────────────────────────────────────
_STATUSES = ["Approved", "Phase 3", "Phase 2", "Phase 1", "Investigative"]

# ─── 实体类型 → (URL 路径前缀, ID 正则) ─────────────────────────────────────────
_ENTITY_META = {
    "adc":             ("/data/adc/details/",            re.compile(r'\bDRG0[A-Z0-9]{5}\b')),
    "antibody":        ("/data/antibody/details/",       re.compile(r'\bANI0[A-Z0-9]{5}\b')),
    "antigen":         ("/data/abt/details/",            re.compile(r'\bTAR0[A-Z0-9]{5}\b')),
    "payload":         ("/data/payload/details/",        re.compile(r'\bPAY0[A-Z0-9]{5}\b')),
    "linker":          ("/data/linker/details/",         re.compile(r'\bLIN0[A-Z0-9]{5}\b')),
    "payload_target":  ("/data/plt/details/",            re.compile(r'\bPATR0[A-Z0-9]{5}\b')),
}

# ─── 硬编码种子：文献已知的全部上市 ADC ID（稳定，用于冷启动） ──────────────────────
# 来源：FDA/EMA 批准 ADC 清单（截至 2025 年）
_SEED_ADC_IDS = [
    "DRG0ERKBH",   # Trastuzumab deruxtecan (T-DXd, Enhertu)
    "DRG0CYMEB",   # Trastuzumab emtansine (T-DM1, Kadcyla)
    "DRG0JWBNH",   # Brentuximab vedotin (Adcetris)
    "DRG0JOHND",   # Gemtuzumab ozogamicin (Mylotarg)
    "DRG0BBQSE",   # Enfortumab vedotin (Padcev)
    "DRG0EKTUN",   # Sacituzumab govitecan (Trodelvy)
    "DRG0SXFSY",   # Inotuzumab ozogamicin (Besylomab)
    "DRG0TKVCB",   # Loncastuximab tesirine (Zynlonta)
    "DRG0QWZIT",   # Polatuzumab vedotin (Polivy)
    "DRG0PNJIT",   # Tisotumab vedotin (Tivdak)
    "DRG0ZOYQV",   # Datopotamab deruxtecan (Dato-DXd, Datroway)
    "DRG0BBKEH",   # Mirvetuximab soravtansine (Elahere)
    "DRG0WOTLF",   # Ado-trastuzumab emtansine (another entry)
    "DRG0HQOZH",   # Belantamab mafodotin (Blenrep)
    "DRG0MWIXQ",   # Cetuximab sarotalocan (Akalux, 日本)
    "DRG0XNOQN",   # Disitamab vedotin (爱地希, 中国)
]

# ─── 请求配置 ─────────────────────────────────────────────────────────────────
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}
_TIMEOUT = (30, 120)
_FETCH_DELAY = 0.8   # 礼貌延迟（秒），避免给服务器造成压力


class ADCdbBronze(BaseBronze):
    """
    ADCdb 铜层：抓取 HTML 页面，按实体类型分目录保存。

    目录结构：
        raw/adcdb/{version}/
            manifest.json
            adc/DRG0ERKBH.html
            antibody/ANI0FIZAK.html
            antigen/TAR0THKZD.html
            payload/PAY0UXDSB.html
            linker/LIN0ECMCR.html
            payload_target/PATR0EGDKN.html
    """

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)
        self._session: Optional[requests.Session] = None

    # ------------------------------------------------------------------ #
    #  公共入口                                                             #
    # ------------------------------------------------------------------ #

    def run(self, version_tag: str, force: bool = False) -> list[Path]:
        """
        执行铜层抓取，返回保存的文件路径列表。

        force=True 时忽略已有文件，强制重新抓取所有页面。
        """
        folder = self.raw_dir / "adcdb" / version_tag
        for entity_type in _ENTITY_META:
            (folder / entity_type).mkdir(parents=True, exist_ok=True)

        manifest_path = folder / "manifest.json"
        manifest = self._load_manifest(manifest_path)

        self._session = self._make_session()

        # ── 步骤 1：种子 ADC ID ──────────────────────────────────────────
        self.log.info("铜层 [ADCdb] ▶ 步骤 1：加载种子 ADC ID")
        for adc_id in _SEED_ADC_IDS:
            manifest.setdefault("adc", {})[adc_id] = manifest.get("adc", {}).get(adc_id)

        # ── 步骤 2：AJAX 发现（尝试获取各状态下的全部 ADC 名称） ──────────────
        self.log.info("铜层 [ADCdb] ▶ 步骤 2：AJAX 发现")
        try:
            ajax_ids = self._discover_via_ajax(folder)
            for adc_id in ajax_ids:
                manifest.setdefault("adc", {}).setdefault(adc_id, None)
            self.log.info(f"  AJAX 发现 {len(ajax_ids)} 个 ADC ID")
        except Exception as e:
            self.log.warning(f"  AJAX 发现失败，跳过：{e}")

        # ── 步骤 3：图遍历下载 ─────────────────────────────────────────────
        self.log.info("铜层 [ADCdb] ▶ 步骤 3：图遍历抓取")
        saved_paths = self._graph_crawl(folder, manifest, force)

        # ── 步骤 4：持久化 manifest ───────────────────────────────────────
        self._save_manifest(manifest_path, manifest)

        # 统计
        counts = {k: len(manifest.get(k, {})) for k in _ENTITY_META}
        self.log.info(
            f"铜层 [ADCdb] 完成："
            + ", ".join(f"{k}={v}" for k, v in counts.items())
        )
        return saved_paths

    # ------------------------------------------------------------------ #
    #  AJAX 发现                                                           #
    # ------------------------------------------------------------------ #

    def _discover_via_ajax(self, folder: Path) -> set[str]:
        """
        尝试通过 Drupal 表单 AJAX 获取各状态下的全部 ADC 名称，
        然后通过搜索结果页解析出 DRG0... ID。
        """
        discovered: set[str] = set()

        # 获取搜索页 form_build_id
        search_page_url = f"{_BASE_URL}/search/adc-by-adc-pair"
        html = self._fetch_html(search_page_url)
        if not html:
            return discovered

        form_build_id = _extract_form_build_id(html)
        if not form_build_id:
            self.log.debug("  未找到 form_build_id，AJAX 发现跳过")
            return discovered

        self.log.debug(f"  form_build_id: {form_build_id[:20]}...")

        for status in _STATUSES:
            adc_names = self._ajax_get_adc_names(form_build_id, status)
            self.log.info(f"  状态={status}：AJAX 返回 {len(adc_names)} 个 ADC 名称")
            for name in adc_names:
                adc_id = self._search_adc_id(status, name)
                if adc_id:
                    discovered.add(adc_id)
                time.sleep(_FETCH_DELAY)

        return discovered

    def _ajax_get_adc_names(self, form_build_id: str, status: str) -> list[str]:
        """
        POST 到 Drupal /system/ajax，模拟用户选择 status 下拉框，
        返回 ADC 名称列表（b 下拉框的全部 option）。
        """
        url = f"{_BASE_URL}/system/ajax"
        payload = {
            "form_build_id": form_build_id,
            "form_id": "adc_search_by_adc_pair_form",
            "_triggering_element_name": "a",
            "_triggering_element_value": status,
            "a": status,
            "b": "",
        }
        try:
            resp = self._session.post(url, data=payload, timeout=_TIMEOUT)
            resp.raise_for_status()
            # Drupal AJAX 返回 JSON 数组，每个元素有 command 和 data
            commands = resp.json()
            for cmd in commands:
                if isinstance(cmd, dict) and cmd.get("command") == "insert":
                    # 从插入的 HTML 中提取 option 值
                    html = cmd.get("data", "")
                    names = re.findall(r'<option[^>]*value="([^"]+)"', html)
                    return [n for n in names if n.strip() and n != "_none"]
        except Exception as e:
            self.log.debug(f"  AJAX POST 失败 ({status}): {e}")
        return []

    def _search_adc_id(self, status: str, adc_name: str) -> Optional[str]:
        """通过搜索结果页从 ADC 名称解析出 DRG0... ID。"""
        url = f"{_SEARCH_URL}?a={quote_plus(status)}&b={quote_plus(adc_name)}"
        html = self._fetch_html(url)
        if html:
            m = re.search(r'\bDRG0[A-Z0-9]{5}\b', html)
            if m:
                return m.group(0)
        return None

    # ------------------------------------------------------------------ #
    #  图遍历下载                                                           #
    # ------------------------------------------------------------------ #

    def _graph_crawl(
        self, folder: Path, manifest: dict, force: bool
    ) -> list[Path]:
        """
        BFS 图遍历：
            ADC 详情页 → 抗原/抗体/载药/连接子/载药靶点 ID
            → 抗原详情页 → 更多 ADC ID
            → 循环直至收敛
        """
        saved: list[Path] = []
        adc_queue: set[str] = set(manifest.get("adc", {}).keys())
        visited_adc: set[str] = set()

        iteration = 0
        while adc_queue:
            iteration += 1
            batch = list(adc_queue)
            adc_queue.clear()
            self.log.info(
                f"  图遍历第 {iteration} 轮：{len(batch)} 个 ADC 待抓取"
            )

            for adc_id in batch:
                if adc_id in visited_adc:
                    continue
                visited_adc.add(adc_id)

                path = self._fetch_entity(folder, "adc", adc_id, force)
                if path:
                    saved.append(path)
                    manifest.setdefault("adc", {})[adc_id] = self._now_iso()

                    # 从 ADC 详情页中提取各组分 ID
                    html = path.read_text(encoding="utf-8", errors="replace")
                    component_ids = _extract_all_ids(html)

                    for etype, ids in component_ids.items():
                        if etype == "adc":
                            # 发现新 ADC → 加入队列
                            for new_id in ids:
                                if new_id not in visited_adc:
                                    adc_queue.add(new_id)
                                    manifest.setdefault("adc", {}).setdefault(new_id, None)
                        else:
                            for eid in ids:
                                manifest.setdefault(etype, {}).setdefault(eid, None)

                time.sleep(_FETCH_DELAY)

            # 抓取各组分详情页（批量，一次图遍历后处理）
            for etype in ["antigen", "antibody", "payload", "linker", "payload_target"]:
                pending = [
                    eid for eid, ts in manifest.get(etype, {}).items()
                    if ts is None or force
                ]
                for eid in pending:
                    path = self._fetch_entity(folder, etype, eid, force)
                    if path:
                        saved.append(path)
                        manifest.setdefault(etype, {})[eid] = self._now_iso()

                        # 抗原页列出全部关联 ADC → 发现新 ADC
                        if etype == "antigen":
                            html = path.read_text(encoding="utf-8", errors="replace")
                            ids = _ENTITY_META["adc"][1].findall(html)
                            for new_id in ids:
                                if new_id not in visited_adc:
                                    adc_queue.add(new_id)
                                    manifest.setdefault("adc", {}).setdefault(new_id, None)

                    time.sleep(_FETCH_DELAY)
                    
            # ── 每轮结束保存进度，防止中断丢失 ──────────────────────────
            self._save_manifest(
                folder / "manifest.json", manifest
            )
        return saved

    # ------------------------------------------------------------------ #
    #  底层抓取                                                             #
    # ------------------------------------------------------------------ #

    def _fetch_entity(
        self, folder: Path, entity_type: str, entity_id: str, force: bool
    ) -> Optional[Path]:
        """
        抓取一个实体的详情页，保存为 {entity_type}/{entity_id}.html。
        若文件已存在且 force=False，则跳过。
        返回保存路径，失败返回 None。
        """
        dest = folder / entity_type / f"{entity_id}.html"
        if dest.exists() and not force:
            return dest

        url_prefix, _ = _ENTITY_META[entity_type]
        url = _BASE_URL + url_prefix + entity_id
        html = self._fetch_html(url)
        if not html:
            return None

        # 检查是否返回了"未找到"页面
        if _is_not_found(html):
            self.log.debug(f"  {entity_type}/{entity_id}：页面不存在，跳过")
            return None

        dest.write_text(html, encoding="utf-8")
        self.log.debug(f"  保存 {entity_type}/{entity_id}.html ({len(html):,} bytes)")
        return dest

    def _fetch_html(self, url: str) -> Optional[str]:
        """GET 请求，返回 HTML 字符串。SSL 失败自动降级到 curl。"""
        try:
            resp = self._session.get(url, timeout=_TIMEOUT)
            resp.raise_for_status()
            return resp.text
        except requests.exceptions.SSLError:
            return self._curl_fetch(url)
        except Exception as e:
            self.log.debug(f"  requests 失败 ({url}): {e}")
            return self._curl_fetch(url)

    def _curl_fetch(self, url: str) -> Optional[str]:
        """curl 降级方案，跳过 TLS 证书验证。"""
        cmd = [
            "curl", "-L", "-k", "--tlsv1.2",
            "--retry", "3", "--retry-delay", "5",
            "--connect-timeout", "30", "--max-time", "60",
            "--silent", "--show-error",
            "-A", _HEADERS["User-Agent"],
            url,
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
            if result.returncode == 0 and result.stdout:
                return result.stdout
            self.log.debug(f"  curl 失败 ({url}): {result.stderr.strip()[:200]}")
        except Exception as e:
            self.log.debug(f"  curl 异常 ({url}): {e}")
        return None

    # ------------------------------------------------------------------ #
    #  Session / Manifest                                                  #
    # ------------------------------------------------------------------ #

    def _make_session(self) -> requests.Session:
        s = requests.Session()
        s.headers.update(_HEADERS)
        # 先用 verify=True（浏览器级 CA），SSL 失败时在 _fetch_html 里降级 curl
        return s

    def _load_manifest(self, path: Path) -> dict:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save_manifest(self, path: Path, manifest: dict):
        manifest["updated"] = self._now_iso()
        path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        self.log.info(f"铜层 [ADCdb] manifest 已更新：{path}")


# ── 工具函数 ──────────────────────────────────────────────────────────────────

def _extract_form_build_id(html: str) -> Optional[str]:
    """从页面 HTML 中提取 Drupal 表单 form_build_id。"""
    m = re.search(r'name="form_build_id"\s+value="([^"]+)"', html)
    return m.group(1) if m else None


def _extract_all_ids(html: str) -> dict:
    """从 HTML 中提取所有实体 ID，按类型分组。"""
    result = {}
    for etype, (_, pattern) in _ENTITY_META.items():
        ids = set(pattern.findall(html))
        if ids:
            result[etype] = ids
    return result


def _is_not_found(html: str) -> bool:
    """判断页面是否为"未找到"或错误页面。"""
    lower = html.lower()
    return any(kw in lower for kw in [
        "page not found", "sorry! nothing is found",
        "404 not found", "access denied",
        "the requested page could not be found",
    ])
