#!/usr/bin/env python3
"""一键运行所有统计维度"""
import subprocess, sys, time
from pathlib import Path

scripts = [
    ("dim1 基础规模",      "dim1_scale_stats.py"),
    ("dim2 网络拓扑",      "dim2_topology.py"),
    ("dim4 证据质量",      "dim4_evidence.py"),
    ("dim5 可学习性",      "dim5_learnability.py"),
    ("dim6 信息流",        "dim6_infoflow.py"),
]

base = Path(__file__).parent
for name, script in scripts:
    print(f"\n{'='*60}")
    print(f"  运行: {name} ({script})")
    print(f"{'='*60}")
    t0 = time.time()
    result = subprocess.run(
        [sys.executable, str(base / script)],
        capture_output=False
    )
    elapsed = time.time() - t0
    status = "✓ 完成" if result.returncode == 0 else "✗ 失败"
    print(f"\n  {status}  耗时 {elapsed:.1f}s")

print("\n\n所有统计完成！结果在 before_gold/output/ 目录")
