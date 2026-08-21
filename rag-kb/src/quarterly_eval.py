"""Phase 5 季度全量评估（运维入口）：每季度运行一次。

复用已验证的评估模块，避免重复实现指标：
  - src.eval_offline.evaluate()  -> 离线检索 Recall@k（不调 LLM，快）
  - src.eval_ragas.evaluate()     -> 端到端 RAGAS 四指标（复刻定义，真实调 LLM 裁判）

汇总为季度报告：
  - Recall@k 均值
  - RAGAS 四指标均值 + 是否达标（对照 config.yaml eval.ragas_thresholds）
  - 失败案例（来自 eval_ragas 内部失败判定）
  - 与上一季基线对比（趋势）

报告落点：
  logs/eval_history/quarterly_<YYYYQn>.json   （每季一份快照）
  logs/eval_history/latest.json                （最近一次，作为新基线）

用法：
  python -m src.quarterly_eval            # 评估当前索引
  python -m src.quarterly_eval --sync-first   # 评估前先增量同步（确保索引最新）
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

from .config import CONFIG
from .eval_offline import evaluate as offline_evaluate
from .eval_ragas import evaluate as ragas_evaluate


def quarter_label(dt: datetime = None) -> str:
    dt = dt or datetime.now()
    q = (dt.month - 1) // 3 + 1
    return f"{dt.year}Q{q}"


def run(sync_first: bool = False) -> dict:
    log_dir = Path(CONFIG["paths"]["log_dir"])
    hist = log_dir / "eval_history"
    hist.mkdir(parents=True, exist_ok=True)

    if sync_first:
        from .sync import run as sync_run
        print("[quarterly] 先增量同步索引 ...")
        sync_run(no_backup=False, rebuild=False)

    # 1) 离线检索评估（Recall@k，不调 LLM）
    print("\n[quarterly] 运行离线检索评估 ...")
    offline = offline_evaluate()

    # 2) 端到端 RAGAS 四指标（真实调 LLM 裁判）
    print("\n[quarterly] 运行端到端 RAGAS 评估（真实调用 LLM）...")
    ragas = ragas_evaluate()

    label = quarter_label()
    # 3) 与上一季基线对比趋势
    prev = None
    latest = hist / "latest.json"
    if latest.exists():
        try:
            prev = json.loads(latest.read_text(encoding="utf-8"))
        except Exception:
            prev = None

    def _trend(cur_v, prev_v):
        if cur_v is None or prev_v is None:
            return "n/a"
        d = round(cur_v - prev_v, 3)
        if d > 0:
            return f"+{d} ↑"
        if d < 0:
            return f"{d} ↓"
        return "0.0 →"

    trend = {}
    offline_ks = offline.get("recall_at_k", {})
    ragas_means = ragas.get("metrics_mean", {})
    if prev:
        prev_offline = prev.get("offline", {}).get("recall_at_k", {})
        prev_ragas = prev.get("ragas", {}).get("metrics_mean", {})
        for k in offline_ks:
            trend[f"recall@{k}"] = _trend(offline_ks.get(k), prev_offline.get(k))
        for m in ragas_means:
            trend[m] = _trend(ragas_means.get(m), prev_ragas.get(m))

    report = {
        "quarter": label,
        "time": datetime.now().isoformat(timespec="seconds"),
        "offline": {
            "n": offline["n"],
            "recall_at_k": offline_ks,
        },
        "ragas": {
            "n": ragas["n"],
            "metrics_mean": ragas_means,
            "thresholds": ragas.get("thresholds", {}),
            "passed": ragas.get("passed", False),
            "n_failures": len(ragas.get("failures", [])),
        },
        "trend_vs_prev": trend,
        "prev_label": prev.get("quarter") if prev else None,
    }

    # 4) 写报告
    (hist / f"quarterly_{label}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (hist / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # 5) 打印摘要
    print(f"\n=== Phase 5 季度评估完成（{label}）===")
    print(f"  离线检索 Recall@k：{offline_ks}")
    print("  RAGAS 四指标均值：")
    for m, v in ragas_means.items():
        t = ragas.get("thresholds", {}).get(m)
        flag = "✅" if (v is not None and t is not None and v >= t) else ("—" if v is None else "❌")
        print(f"    {m:16s} = {v}  (阈值 {t}) {flag}")
    print(f"  整体达标：{'是 ✅' if ragas.get('passed') else '否 ❌'}  失败案例：{len(ragas.get('failures', []))} 条")
    if trend:
        print(f"  对比上季（{report['prev_label']}）：")
        for k, v in trend.items():
            print(f"    {k:16s} {v}")
    print(f"  报告：{hist / f'quarterly_{label}.json'}")
    return report


def main():
    ap = argparse.ArgumentParser(description="Phase 5 季度全量评估（运维入口）")
    ap.add_argument("--sync-first", action="store_true", help="评估前先增量同步索引")
    args = ap.parse_args()
    run(sync_first=args.sync_first)


if __name__ == "__main__":
    main()
