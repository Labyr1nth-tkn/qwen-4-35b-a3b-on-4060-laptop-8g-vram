#!/usr/bin/env python3
"""从 bench/raw 下的原始 JSON 生成 bench/summary.md。

只依赖 Python 标准库。用法：
    python tools/make_bench_summary.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "bench" / "raw"
OUT = ROOT / "bench" / "summary.md"


def load(name):
    with open(RAW / name, encoding="utf-8") as f:
        return json.load(f)


def fmt(value, nd=1):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{nd}f}"
    return str(value)


def speed_section():
    runs = [
        ("6_human_q4 + Q4_0 MTP（int8 KV）", "speed_6human_q4mtp.json"),
        ("turbo128k（k8v4 + turbo 旋钮）", "speed_turbo128k.json"),
    ]
    lines = [
        "## 1. 速度（OpenAI 兼容接口，客户端墙钟口径）",
        "",
        "| 运行 | 场景 | 解码 t/s（客户端） | 解码 t/s（引擎） | 预填充 t/s（客户端） | 预填充 t/s（引擎） | TTFT（s） | MTP 接受率 | 峰值 VRAM（MiB） |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for title, name in runs:
        data = load(name)
        for key, label in (
            ("speed_code", "代码生成"),
            ("speed_prose", "中文散文"),
            ("prefill_4k", "4K 预填充"),
        ):
            test = data["tests"].get(key)
            if not test:
                continue
            es = test.get("engine_stats") or {}
            lines.append(
                "| {run} | {label} | {dec} | {edec} | {pre} | {epre} | {ttft} | {acc} | {vram} |".format(
                    run=title,
                    label=label,
                    dec=fmt(test.get("wall_decode_tps")),
                    edec=fmt(es.get("engine_decode_tps")),
                    pre=fmt(test.get("wall_prefill_tps")),
                    epre=fmt(es.get("engine_prefill_tps")),
                    ttft=fmt(test.get("ttft_s"), 2),
                    acc=(f"{fmt(es.get('draft_accept_pct'))}%" if es.get("draft_accept_pct") is not None else "—"),
                    vram=fmt(test.get("gpu_peak_vram_mib"), 0),
                )
            )
    lines.append("")
    lines.append(
        "> 客户端 t/s 是 完成 token 数 / 墙钟时间（含网络与调度开销）；引擎 t/s 是引擎内部计时，"
        "因此引擎口径通常略高。`—` 表示该次运行的原始记录未落引擎内计时。"
    )
    lines.append("")
    return lines


def longctx_section():
    data = load("longctx_6human_q4mtp.json")
    lines = [
        "## 2. 长上下文 NIAH（6_human_q4 + Q4_0 MTP，int8 KV）",
        "",
        "| 标称深度 | 实际 prompt tokens | TTFT（s） | 预填充 t/s（客户端） | 预填充 t/s（引擎） | 解码 t/s（引擎） | 峰值 VRAM（MiB） | NIAH 得分 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for depth in ("20480", "65536", "100000"):
        item = data["depths"].get(depth)
        if not item:
            continue
        es = item.get("engine_stats") or {}
        grade = item.get("grade") or {}
        score = grade.get("score")
        max_score = grade.get("max")
        score_text = f"{score}/{max_score}" if score is not None else "—"
        lines.append(
            "| {d} | {pt} | {ttft} | {pre} | {epre} | {edec} | {vram} | {score} |".format(
                d=f"{int(depth):,}",
                pt=fmt(item.get("prompt_tokens"), 0),
                ttft=fmt(item.get("ttft_s"), 2),
                pre=fmt(item.get("wall_prefill_tps")),
                epre=fmt(es.get("engine_prefill_tps")),
                edec=fmt(es.get("engine_decode_tps")),
                vram=fmt(item.get("gpu_peak_vram_mib"), 0),
                score=score_text,
            )
        )
    lines.append("")
    lines.append(
        "> NIAH 题面要求从 2 万字级别的大文档里定位三处密码线索（保管人、密码、审判记录的矛盾），"
        "并用连续长文续写；每档 25 分为满分。"
    )
    lines.append("")
    return lines


def hard_bench_section():
    files = [
        ("6_human_q4 + Q4_0 MTP", "hard_bench30_6human_q4mtp.json"),
        ("turbo128k 编码预设", "hard_bench30_turbo_coding.json"),
        ("编码预设（int8 KV）", "hard_bench30_int8_coding.json"),
        ("QQ 预设（关闭思考）", "hard_bench30_qq_off.json"),
    ]
    lines = [
        "## 3. hard_bench_30（30 题：数学 8 / 代码 8 / 工具 7 / 中文 7）",
        "",
        "| 运行 | 通过 | 准确率 | 总耗时（s） | 平均 t/s | math | code | tools | chinese | 失败题 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for title, name in files:
        data = load(name)
        pillars = data.get("pillars") or {}
        def pillar(key):
            p = pillars.get(key) or {}
            return f"{p.get('pass', 0)}/{p.get('total', 0)}"
        failed = [item["id"] for item in data.get("items", []) if not item.get("passed")]
        lines.append(
            "| {title} | {p}/{n} | {acc}% | {wall} | {tps} | {math} | {code} | {tools} | {cn} | {fail} |".format(
                title=title,
                p=data.get("total_pass"),
                n=data.get("total_items"),
                acc=fmt(data.get("accuracy_pct")),
                wall=fmt(data.get("wall_total_s")),
                tps=fmt(data.get("avg_wall_tps")),
                math=pillar("math"),
                code=pillar("code"),
                tools=pillar("tools"),
                cn=pillar("chinese"),
                fail="、".join(failed) if failed else "—",
            )
        )
    lines.append("")
    lines.append(
        "> 温度等采样参数由各预设决定；`QQ 预设`关闭了思考，因此速度更快但准确率下降。"
        "失败题与逐题 prompt/回答均保存在 `bench/raw/` 对应 JSON 的 `items` 字段中。"
    )
    lines.append("")
    return lines


def main():
    lines = [
        "# 实测结果汇总",
        "",
        "> 本文件由 `tools/make_bench_summary.py` 从 `bench/raw/` 的原始 JSON 自动生成，请勿手改。",
        "",
        "测试机：i9-13900HK / 32GB DDR5-5200 / RTX 4060 Laptop 8GB / Windows 11 / "
        "Strata 0.1.77 CUDA13；模型：Qwen4-35B-A3B UD-IQ4_XS 主干 + Q4_K_XL PLE 分片 + Q4_0 MTP。",
        "",
    ]
    lines += speed_section()
    lines += longctx_section()
    lines += hard_bench_section()
    lines += [
        "## 4. 口径说明",
        "",
        "- 所有 t/s 均为本地实测，非厂商宣传值；不同机器、不同驱动、不同量化不可直接横向比较。",
        "- 速度测试使用同一套固定提示词，包含代码生成、中文长散文、4K 预填充三类。",
        "- 长上下文测试关注的是「高噪声文档中定位 + 连贯续写」，不等价于完整的 RULER/LongBench 套件。",
        "- hard_bench_30 是本次实验自定义的 30 题小集，用于横向对比不同配置，非公开榜单。",
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written: {OUT}")
    print(f"lines: {len(lines)}")


if __name__ == "__main__":
    main()
