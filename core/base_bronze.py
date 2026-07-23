"""
铜层基类 (Base Bronze Layer)

职责：纯粹的"数据搬运工"工具集。
只提供通用工具方法（下载、MD5、元数据读写），不包含任何数据源的具体逻辑。
每个数据源的 Adapter 继承此类，只需实现 run() 方法。
"""
import hashlib
import json
import logging
import subprocess
import time
from datetime import datetime
from pathlib import Path

import requests


class BaseBronze:
    MAX_RETRIES = 3
    RETRY_DELAY = 5  # seconds

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        self.raw_dir = Path(raw_dir)
        self.log = logger

    # ------------------------------------------------------------------ #
    # 工具方法（子类可直接调用）                                            #
    # ------------------------------------------------------------------ #

    def _md5(self, path: Path) -> str:
        h = hashlib.md5()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    def _read_meta(self, meta_path: Path) -> dict:
        if meta_path.exists():
            return json.loads(meta_path.read_text(encoding="utf-8"))
        return {}

    def _write_meta(self, meta_path: Path, data: dict):
        meta_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def _download_stream(self, url: str, dest: Path, timeout=(30, 600)) -> str:
        """
        流式下载 url 到 dest，返回远端 ETag（未知时返回 "unknown"）。
        遇到 SSL 错误自动切换 curl 子进程。失败超过 MAX_RETRIES 次后抛出异常。
        使用 .tmp 临时文件，下载完成后原子重命名，防止产生损坏文件。
        """
        tmp = dest.with_suffix(".tmp")
        remote_etag = "unknown"

        for attempt in range(self.MAX_RETRIES):
            try:
                with requests.get(url, stream=True, timeout=timeout) as r:
                    r.raise_for_status()
                    remote_etag = r.headers.get("ETag", "unknown")
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_content(chunk_size=65536):
                            if chunk:
                                f.write(chunk)
                tmp.rename(dest)
                return remote_etag

            except requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    raise  # 404 不重试，直接上抛
                self.log.warning(f"HTTP 错误 ({attempt + 1}/{self.MAX_RETRIES}): {e}")
                if tmp.exists():
                    tmp.unlink()
                if attempt == self.MAX_RETRIES - 1:
                    raise
                time.sleep(self.RETRY_DELAY)

            except requests.exceptions.SSLError:
                self.log.warning("遇到 SSL 错误，切换 curl 子进程下载...")
                if tmp.exists():
                    tmp.unlink()
                return self._curl_download(url, dest)

            except (
                requests.exceptions.Timeout,
                requests.exceptions.ConnectionError,
                requests.exceptions.ChunkedEncodingError,
            ) as e:
                self.log.warning(f"下载失败 ({attempt + 1}/{self.MAX_RETRIES}): {e}")
                if tmp.exists():
                    tmp.unlink()
                if attempt == self.MAX_RETRIES - 1:
                    raise
                time.sleep(self.RETRY_DELAY)

        return remote_etag

    def _curl_download(self, url: str, dest: Path) -> str:
        """SSL 不兼容时的 curl 降级方案（如 KEGG、UniProt FTP）。"""
        tmp = dest.with_suffix(".tmp")
        cmd = [
            "curl", "-L", "--retry", "5", "--retry-delay", "10",
            "--retry-all-errors",          # 重试 SSL/连接错误（curl 7.71+）
            "--connect-timeout", "30", "--max-time", "1800",
            "--silent", "--show-error",
            "-o", str(tmp), url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"curl 下载失败: {result.stderr.strip()}")
        tmp.rename(dest)
        return "unknown"

    def _now_iso(self) -> str:
        return datetime.now().isoformat(timespec="seconds")

    # ------------------------------------------------------------------ #
    # 子类必须实现                                                          #
    # ------------------------------------------------------------------ #

    def run(self, version_tag: str) -> list[Path]:
        """
        执行铜层下载流水线，返回已下载文件路径列表（供银层消费）。
        子类须实现此方法。
        """
        raise NotImplementedError
