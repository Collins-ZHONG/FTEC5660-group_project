"""Reviewable topic lexicon: the local vector source for A05.

This is not a semantic model, only the engineering starting point that lets the whole pipeline run
offline. Swapping in a multilingual embedding provider means replacing `embed`; ranking and evidence
logic stay unchanged. The lexicon is open: text outside the vocabulary still gets a non-zero vector and
is never excluded.

The lexicon intentionally mixes English and Chinese keywords. The Chinese entries are matching patterns
for Chinese-language student input, not prose, so they are kept as data.
"""

from __future__ import annotations

import math
import re

TOPIC_LEXICON: dict[str, tuple[str, ...]] = {
    "quant_finance": (
        "mathematical finance", "financial engineering", "derivative", "option pricing",
        "portfolio", "asset pricing", "risk management", "stochastic control",
        "actuarial", "insurance", "market making", "high-frequency", "mean-variance",
        "金融工程", "金融数学", "衍生品", "期权", "投资组合", "风险管理", "保险", "精算",
    ),
    "reinforcement_learning": (
        "reinforcement learning", "actor-critic", "policy gradient", "q-learning",
        "markov decision", "regret bound", "optimal execution",
        "强化学习", "策略梯度", "马尔可夫决策",
    ),
    "machine_learning": (
        "machine learning", "deep learning", "neural network", "transformer",
        "generative model", "diffusion model", "representation learning",
        "机器学习", "深度学习", "神经网络", "生成模型", "扩散模型",
    ),
    "graph_data_mining": (
        "graph", "network analysis", "community detection", "data mining",
        "knowledge graph", "social network",
        "图", "网络分析", "社区发现", "数据挖掘", "知识图谱",
    ),
    "nlp_text": (
        "natural language", "language model", "llm", "information retrieval",
        "text mining", "sentiment", "question answering", "agent",
        "自然语言", "语言模型", "信息检索", "文本挖掘", "情感分析", "智能体",
    ),
    "statistics_inference": (
        "statistical", "causal inference", "bayesian", "estimation", "high-dimensional",
        "asymptotic", "hypothesis", "survival analysis",
        "统计", "因果推断", "贝叶斯", "估计", "高维",
    ),
    "data_systems": (
        "database", "query processing", "storage", "distributed system",
        "data management", "benchmark",
        "数据库", "查询处理", "存储", "分布式系统", "数据管理",
    ),
}

_ASCII = re.compile(r"^[a-z0-9 \-']+$")
_WORD = re.compile(r"[a-z][a-z0-9\-]{1,}")
_CJK = re.compile(r"[\u4e00-\u9fff]")
HASH_DIM = 256


def _count(haystack: str, needle: str) -> int:
    if _ASCII.match(needle):
        return len(re.findall(r"\b" + re.escape(needle) + r"\b", haystack))
    return haystack.count(needle)


def _hash_bucket(token: str) -> int:
    h = 0
    for ch in token:
        h = (h * 131 + ord(ch)) & 0xFFFFFFFF
    return h % HASH_DIM


def _tokens(text: str) -> list[str]:
    low = text.lower()
    words = _WORD.findall(low)
    chars = _CJK.findall(low)
    bigrams = ["".join(p) for p in zip(chars, chars[1:])] if len(chars) > 1 else chars
    return words + bigrams


def embed(text: str) -> list[float]:
    """Combined topic + hashed bag-of-words vector, L2 normalized.

    The lexicon alone makes a single-dimension hit score cos=1 and every candidate tie; the hashed bag
    of words provides smooth separation.
    """
    low = text.lower()
    topic = [float(sum(_count(low, kw) for kw in kws)) * 2.0 for kws in TOPIC_LEXICON.values()]

    bag = [0.0] * HASH_DIM
    for tok in _tokens(text):
        bag[_hash_bucket(tok)] += 1.0
    scale = math.sqrt(sum(b * b for b in bag)) or 1.0
    bag = [b / scale for b in bag]

    vec = topic + bag
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return [0.0] * len(vec)
    return [v / norm for v in vec]


def is_zero(vec: list[float]) -> bool:
    return not any(vec)


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity. Returns 0.0 for a zero vector; the caller records the zero_vector state."""
    if is_zero(a) or is_zero(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return max(0.0, min(1.0, dot / (na * nb)))


PROVIDER_VERSION = "topic-lexicon-0.1.0"
