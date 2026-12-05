"""A 的离线纵向模拟：TXT → ProfessorRecord → 双 max 排序 → 证据边。

不访问网络、不写数据库；输出的 samples/ 是交给 C 的合成样例（开发期产物）。
运行：python -m app.demo   （工作目录 apps/api）
"""

from __future__ import annotations

import json
import pathlib
import re

from . import faculty_extract as fe
from . import matching
from . import source_reader as sr
from .schemas import (
    MatchRequest,
    MatchResponse,
    ProfessorRecord,
    QuestionnaireResponse,
    ResearchQuestion,
    ResumeFact,
    StudentProfile,
)

DATA_DIR = pathlib.Path(__file__).resolve().parents[3] / "data" / "profs_original"
SAMPLES = pathlib.Path(__file__).resolve().parents[1] / "samples"

LINK_RE = re.compile(r"\[([^\]\[]+)\]\([^)\s]+\)")


def normalize_span(s: str) -> str:
    s = LINK_RE.sub(lambda m: m.group(1), s)
    s = s.replace("_", "")
    return " ".join(s.split())


def verify_offsets(records: list[ProfessorRecord], data_dir: pathlib.Path) -> tuple[int, int]:
    """每条研究块必须能在来源 txt 的 [char_start, char_end) 处定位。"""
    ok = bad = 0
    for rec in records:
        for chunk in rec.research_chunks:
            if not chunk.source_file:
                bad += 1
                continue
            # 必须按字节读入：read_text() 会把 \r\n 转成 \n，偏移就错位了
            text = (data_dir / chunk.source_file).read_bytes().decode("utf-8", "replace")
            if normalize_span(text[chunk.char_start:chunk.char_end]) == normalize_span(chunk.quote):
                ok += 1
            else:
                bad += 1
    return ok, bad


def synthetic_student() -> tuple[StudentProfile, QuestionnaireResponse]:
    """合成学生资料：不含任何真实个人信息。"""
    student = StudentProfile(
        student_id="stu_synthetic_001",
        confirmed_facts=[
            ResumeFact(fact_id="exp_001",
                       text="用 DQN 做投资组合权重分配，回测夏普比率提升 0.3", confirmed=True),
            ResumeFact(fact_id="exp_002",
                       text="用图神经网络检测交易网络中的资金环路，召回率 0.81", confirmed=True),
            ResumeFact(fact_id="exp_003",
                       text="解析年报文本构建情绪因子，但尚未验证有效性", confirmed=False),
        ],
    )
    questionnaire = QuestionnaireResponse(
        research_questions=[
            ResearchQuestion(question_id="q1",
                             text="想研究强化学习在资产配置与算法交易中的应用", priority=1),
            ResearchQuestion(question_id="q2",
                             text="想研究图挖掘在金融风控中的应用", priority=2),
            ResearchQuestion(question_id="q3",
                             text="想研究自然语言处理在金融文本分析中的应用", priority=3),
        ],
        purpose="phd",
        method_preferences=["reinforcement learning", "graph"],
    )
    return student, questionnaire


def verify_scores(payload: list[dict]) -> tuple[int, int]:
    """E、I 必须能从返回的证据边复算，S 必须是 0.7E+0.3I。"""
    ok = bad = 0
    for case in payload:
        resp = case["response"]
        for r in resp["results"]:
            exp = [e for e in r["evidence"] if e["student_input_type"] == "experience"]
            q = [e for e in r["evidence"] if e["student_input_type"] == "research_question"]
            good = True
            if resp["mode"] == "explore":
                good = r["E"] is None and r["S"] == r["I"] and not exp
            elif exp and q:
                good = (abs(r["E"] - max(e["similarity_r"] for e in exp)) < 1e-6
                        and abs(r["I"] - max(e["similarity_r"] for e in q)) < 1e-6
                        and abs(r["S"] - (0.7 * r["E"] + 0.3 * r["I"])) < 1e-3)
            ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
    return ok, bad


def run() -> int:
    profiles, statements = sr.read_all(DATA_DIR)
    records, report = fe.extract_all(profiles, statements)
    ok, bad = verify_offsets(records, DATA_DIR)

    student, questionnaire = synthetic_student()
    ctx = matching.MatchContext(student=student, questionnaire=questionnaire, professors=records)

    cases: list[tuple[str, MatchRequest]] = [
        ("scenario1_one_experience",
         MatchRequest(research_question_id="q1", selected_experience_ids=["exp_001"], mode="normal")),
        ("scenario2_two_experiences_q1",
         MatchRequest(research_question_id="q1", selected_experience_ids=["exp_001", "exp_002"],
                      mode="normal")),
        ("scenario2_two_experiences_q2",
         MatchRequest(research_question_id="q2", selected_experience_ids=["exp_001", "exp_002"],
                      mode="normal")),
        ("scenario2_two_experiences_q3",
         MatchRequest(research_question_id="q3", selected_experience_ids=["exp_001", "exp_002"],
                      mode="normal")),
        ("scenario3_explore_no_experience",
         MatchRequest(research_question_id="q1", selected_experience_ids=[], mode="explore")),
    ]

    payload = []
    print(f"读入 {len(profiles)} 份导师档案，跳过 {len(statements)} 份说明文件")
    print(f"研究块 {report.chunks_total} 个；偏移校验 {ok} 通过 / {bad} 失败")
    print(f"招募状态 {report.recruitment}\n")

    for name, req in cases:
        resp: MatchResponse = matching.match(req, ctx)
        payload.append({
            "scenario": name,
            "synthetic_student_data": True,
            "contract_version": "0.1.0",
            "request": req.model_dump(),
            "response": resp.model_dump(),
        })
        print(f"{name}  mode={resp.mode}")
        for r in resp.results[:5]:
            e = "null" if r.E is None else f"{r.E:.3f}"
            print(f"   {r.rank}. {r.supervisor.display_name:<22} E={e:<6} I={r.I:.3f} "
                  f"S={r.S:.3f}  {r.recruitment.state.value}")
        print()

    SAMPLES.mkdir(parents=True, exist_ok=True)
    score_ok, score_bad = verify_scores(payload)
    print(f"分数复算校验 {score_ok} 通过 / {score_bad} 失败")
    keep = {"Jia, Yanwei", "Wong, Hoi Ying", "Cheng, James"}
    sample_records = [r.model_dump() for r in records if r.display_name in keep]
    (SAMPLES / "professor_records_sample.json").write_text(
        json.dumps({"sample_data": True, "records": sample_records},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (SAMPLES / "match_results_sample.json").write_text(
        json.dumps({"cases": payload}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (SAMPLES / "coverage_report.json").write_text(
        json.dumps(report.as_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"samples 写入 {SAMPLES}")
    return 0 if bad == 0 and score_bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run())
