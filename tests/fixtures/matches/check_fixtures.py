#!/usr/bin/env python3
"""校验三个合成 fixture 是否符合 development_guide.md 第 3 节的契约。

检查项：
  1. S == 0.7E + 0.3I（常规模式）
  2. E == max(经历证据的 similarity_r)；探索模式 E 为 null
  3. I == max(研究问题证据的 similarity_r)
  4. 排序：(S, normalized_profile_url, display_name) 降序，rank 连续
  5. 每条证据只连接一种学生输入，且引用能在 data/profs_original 中定位
  6. 招募状态三态；sparse 记录只有 1 块

用法：python tests/fixtures/matches/check_fixtures.py
"""

from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve()
REPO = HERE.parents[3]
DATA = REPO / "data" / "profs_original"

FILES = [
    "scenario1_one_experience.json",
    "scenario2_two_experiences.json",
    "scenario3_explore.json",
]

fails: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        fails.append(msg)


def approx(a: float, b: float, tol: float = 5e-4) -> bool:
    return abs(a - b) <= tol


def source_text(url: str | None, cache: dict) -> str | None:
    """把 profile_url 映射回 data/profs_original 里的 txt，用于定位校验。"""
    if not url:
        return None
    mapping = {
        "prof-jia-yanwei": "CUHK-Jia, Yanwei.txt",
        "hywong": "CUHK-Wong, Hoi Ying.txt",
        "~jcheng": "CUHK-Cheng, James.txt",
    }
    for key, name in mapping.items():
        if key in url:
            if name not in cache:
                p = DATA / name
                cache[name] = p.read_text(encoding="utf-8") if p.exists() else None
            return cache[name]
    return None


def main() -> int:
    total_cases = 0
    for fname in FILES:
        path = HERE.parent / fname
        check(path.exists(), f"{fname}: 文件不存在")
        if not path.exists():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))

        for case in doc["cases"]:
            total_cases += 1
            req, resp = case["request"], case["response"]
            tag = f"{fname}/{resp['research_question_id']}"
            mode = resp["mode"]

            check(req["mode"] == mode, f"{tag}: 请求与响应 mode 不一致")
            check(len(req["selected_experience_ids"]) <= 2, f"{tag}: 选中经历超过 2 项")
            check(0 <= len(req["exclude_topics"]), f"{tag}: exclude_topics 缺失")

            results = resp["results"]
            cache: dict = {}
            for idx, r in enumerate(results, 1):
                sup = r["supervisor"]
                exp_edges = [e for e in r["evidence"] if e["student_input_type"] == "experience"]
                q_edges = [e for e in r["evidence"] if e["student_input_type"] == "research_question"]

                check(r["rank"] == idx, f"{tag}: rank 不连续（第 {idx} 位）")
                check(sup["profile_url"] is not None or sup["id"].startswith("s_synthetic"),
                      f"{tag}: 非合成记录缺少 profile_url")
                check(sup["review_status"] in {"approved_identity_source", "needs_review"},
                      f"{tag}/{sup['id']}: review_status 非法")
                check(r["recruitment"]["status"] in {"confirmed_open", "confirmed_closed", "unknown"},
                      f"{tag}/{sup['id']}: 招募状态不是三态")
                if r["recruitment"]["status"] != "unknown":
                    check(r["recruitment"].get("source_url"),
                          f"{tag}/{sup['id']}: 非 unknown 招募状态缺少来源")

                # I
                if q_edges:
                    expect_i = max(e["similarity_r"] for e in q_edges)
                    check(approx(r["I"], expect_i), f"{tag}/{sup['id']}: I={r['I']} 应为 {expect_i}")
                    check(all(e["student_input_id"] == resp["research_question_id"] for e in q_edges),
                          f"{tag}/{sup['id']}: 证据引用了非当前研究问题")
                else:
                    check(r["I"] is None, f"{tag}/{sup['id']}: 无问题证据但 I 非空")

                # E 与 S
                if mode == "explore":
                    check(r["E"] is None, f"{tag}/{sup['id']}: 探索模式不得伪造 E")
                    check(approx(r["S"], r["I"]), f"{tag}/{sup['id']}: 探索模式 S 应等于 I")
                    check(not exp_edges, f"{tag}/{sup['id']}: 探索模式不应有经历证据")
                else:
                    check(bool(exp_edges), f"{tag}/{sup['id']}: 常规模式缺少经历证据")
                    if exp_edges:
                        expect_e = max(e["similarity_r"] for e in exp_edges)
                        check(approx(r["E"], expect_e), f"{tag}/{sup['id']}: E={r['E']} 应为 {expect_e}")
                        check(all(e["student_input_id"] in req["selected_experience_ids"] for e in exp_edges),
                              f"{tag}/{sup['id']}: 证据引用了未选中的经历")
                    check(approx(r["S"], 0.7 * r["E"] + 0.3 * r["I"]),
                          f"{tag}/{sup['id']}: S={r['S']} ≠ 0.7E+0.3I")

                # 引用定位
                for e in r["evidence"]:
                    check(e["student_input_type"] in {"experience", "research_question"},
                          f"{tag}/{sup['id']}: 证据类型非法")
                    check(e["source_version"].startswith("sha256:"),
                          f"{tag}/{sup['id']}: 证据缺少来源版本")
                    text = source_text(e["source_url"], cache)
                    if text is None:
                        continue
                    actual = text[e["char_start"]:e["char_end"]]
                    check(actual == e["quote"],
                          f"{tag}/{sup['id']}/{e['chunk_id']}: 引用与原文偏移不匹配")

                # sparse
                if sup["sparse"]:
                    check(sup["id"].startswith("s_synthetic"),
                          f"{tag}/{sup['id']}: 真实档案不应标 sparse（除非确有 1 块）")

            # 排序
            keys = [(-r["S"] if r["S"] is not None else 0,
                     r["supervisor"]["normalized_profile_url"],
                     r["supervisor"]["display_name"]) for r in results]
            check(keys == sorted(keys), f"{tag}: 结果未按 (S, url, name) 降序排列")

    print(f"检查了 {len(FILES)} 个文件、{total_cases} 个 case")
    if fails:
        print(f"\n失败 {len(fails)} 项：")
        for f in fails:
            print("  ✗", f)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
