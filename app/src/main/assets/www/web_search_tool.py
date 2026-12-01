# -*- coding: utf-8 -*-
"""
联网搜索工具 web_search —— 可直接接入 Myworkbuddy 工具注册中心
================================================================
功能：为智能体提供联网实时搜索能力，返回标题 / 链接 / 摘要 / 发布时间。
后端：支持 Tavily / Bing Web Search / SearXNG，通过环境变量 SEARCH_BACKEND 切换。
特性：请求缓存（TTL）、限流、超时、内容清洗、敏感词脱敏、审计日志。

接入步骤（开发/运维人员执行）：
  1. 安装依赖：pip install httpx
  2. 设置环境变量（三选一）：
     - Tavily：  export TAVILY_API_KEY=xxx          （默认后端）
     - Bing：    export SEARCH_BACKEND=bing
                 export BING_SEARCH_API_KEY=xxx
                 export BING_CUSTOM_CONFIG_ID=xxx
     - SearXNG： export SEARCH_BACKEND=searxng
                 export SEARXNG_BASE_URL=http://localhost:8080
  3. 在智能体工具注册中心注册本工具（见文件末尾 REGISTER 示例），
     并允许在「实时信息 / 天气 / 新闻 / 最新数据」等意图下触发。
  4. 将 run() 作为工具调用入口，传入 arguments = {"query": str, "max_results": int, ...}

作者：Myworkbuddy 交付物
日期：2026-12-01
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger("web_search")
logging.basicConfig(level=logging.INFO)

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
SEARCH_BACKEND = os.getenv("SEARCH_BACKEND", "tavily").strip().lower()
REQUEST_TIMEOUT = float(os.getenv("WEBSEARCH_TIMEOUT", "10"))
CACHE_TTL_SECONDS = int(os.getenv("WEBSEARCH_CACHE_TTL", "3600"))   # 默认缓存 1 小时
RATE_LIMIT_PER_MINUTE = int(os.getenv("WEBSEARCH_RATE_LIMIT", "20"))
MAX_RESULTS_DEFAULT = int(os.getenv("WEBSEARCH_MAX_RESULTS", "5"))

# 敏感信息脱敏模式（手机号、身份证、邮箱、API Key 形态）
_PRIVACY_PATTERNS = [
    (re.compile(r"1[3-9]\d{9}"), "<手机号已脱敏>"),
    (re.compile(r"\d{15}(\d{2}[0-9Xx])?"), "<身份证已脱敏>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<邮箱已脱敏>"),
    (re.compile(r"\b(sk|pk|AKIA)[-A-Za-z0-9]{16,}\b"), "<密钥已脱敏>"),
]

# 内容清洗：去掉脚本标签与跟踪参数
_SCRIPT_RE = re.compile(r"<script[\s\S]*?</script>", re.IGNORECASE)
_TRACKING_RE = re.compile(r"([?&])(utm_\w+|gclid|fbclid|ref)=\w+")


# ---------------------------------------------------------------------------
# 数据结构与缓存 / 限流
# ---------------------------------------------------------------------------
@dataclass
class SearchResult:
    title: str
    url: str
    content: str
    published_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "content": self.content,
            "published_at": self.published_at,
        }


class _TTLCache:
    """线程安全的 TTL 缓存。"""

    def __init__(self, ttl_seconds: int):
        self.ttl = ttl_seconds
        self._store: Dict[str, tuple[float, list[SearchResult]]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[list[SearchResult]]:
        with self._lock:
            item = self._store.get(key)
            if not item:
                return None
            expires, value = item
            if time.time() > expires:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: list[SearchResult]) -> None:
        with self._lock:
            self._store[key] = (time.time() + self.ttl, value)


class _RateLimiter:
    """基于滑动窗口的每分钟限流。"""

    def __init__(self, limit_per_minute: int):
        self.limit = limit_per_minute
        self._hits: List[float] = []
        self._lock = threading.Lock()

    def allow(self) -> bool:
        now = time.time()
        with self._lock:
            self._hits = [t for t in self._hits if now - t < 60]
            if len(self._hits) >= self.limit:
                return False
            self._hits.append(now)
            return True


_cache = _TTLCache(CACHE_TTL_SECONDS)
_limiter = _RateLimiter(RATE_LIMIT_PER_MINUTE)


# ---------------------------------------------------------------------------
# 工具函数：脱敏、清洗、摘要截断
# ---------------------------------------------------------------------------
def _sanitize(text: str) -> str:
    text = _SCRIPT_RE.sub("", text)
    text = _TRACKING_RE.sub(r"\1", text)
    for pattern, replacement in _PRIVACY_PATTERNS:
        text = pattern.sub(replacement, text)
    return text.strip()


def _hash_key(query: str, max_results: int, backend: str) -> str:
    raw = f"{backend}:{query.strip().lower()}:{max_results}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _to_text(results: list[SearchResult], max_chars: int = 3000) -> str:
    """把结果序列化为供大模型二次加工的纯文本。"""
    lines: List[str] = []
    total = 0
    for i, r in enumerate(results, 1):
        block = f"[{i}] {r.title}\n{r.url}\n{r.content}"
        if r.published_at:
            block += f"\n发布时间: {r.published_at}"
        total += len(block)
        if total > max_chars:
            break
        lines.append(block)
    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# 搜索后端
# ---------------------------------------------------------------------------
class _BaseBackend:
    name = "base"

    def search(self, query: str, max_results: int) -> list[SearchResult]:
        raise NotImplementedError


class TavilyBackend(_BaseBackend):
    name = "tavily"

    def __init__(self, api_key: str):
        self.api_key = api_key

    def search(self, query: str, max_results: int) -> list[SearchResult]:
        if httpx is None:
            raise RuntimeError("缺少 httpx 依赖，请执行 pip install httpx")
        resp = httpx.post(
            "https://api.tavily.com/search",
            json={
                "api_key": self.api_key,
                "query": query,
                "max_results": max_results,
                "search_depth": "basic",
            },
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("results", [])[:max_results]:
            results.append(
                SearchResult(
                    title=_sanitize(item.get("title", "")),
                    url=item.get("url", ""),
                    content=_sanitize(item.get("content", "")),
                    published_at=item.get("published_date"),
                )
            )
        return results


class BingBackend(_BaseBackend):
    name = "bing"

    def __init__(self, api_key: str, config_id: str):
        self.api_key = api_key
        self.config_id = config_id

    def search(self, query: str, max_results: int) -> list[SearchResult]:
        if httpx is None:
            raise RuntimeError("缺少 httpx 依赖，请执行 pip install httpx")
        resp = httpx.get(
            "https://api.bing.microsoft.com/v7.0/custom/search",
            params={"q": query, "customconfig": self.config_id, "count": max_results},
            headers={"Ocp-Apim-Subscription-Key": self.api_key},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("webPages", {}).get("value", [])[:max_results]:
            results.append(
                SearchResult(
                    title=_sanitize(item.get("name", "")),
                    url=item.get("url", ""),
                    content=_sanitize(item.get("snippet", "")),
                    published_at=item.get("dateLastCrawled"),
                )
            )
        return results


class SearXNGBackend(_BaseBackend):
    name = "searxng"

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def search(self, query: str, max_results: int) -> list[SearchResult]:
        if httpx is None:
            raise RuntimeError("缺少 httpx 依赖，请执行 pip install httpx")
        resp = httpx.get(
            f"{self.base_url}/search",
            params={"q": query, "format": "json"},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("results", [])[:max_results]:
            content = _sanitize(item.get("content", ""))
            if not content and item.get("title"):
                content = _sanitize(item.get("title", ""))
            results.append(
                SearchResult(
                    title=_sanitize(item.get("title", "")),
                    url=item.get("url", ""),
                    content=content,
                    published_at=item.get("publishedDate"),
                )
            )
        return results


def _build_backend() -> _BaseBackend:
    if SEARCH_BACKEND == "bing":
        key = os.getenv("BING_SEARCH_API_KEY", "")
        cfg = os.getenv("BING_CUSTOM_CONFIG_ID", "")
        if not key or not cfg:
            raise ValueError("Bing 后端需要 BING_SEARCH_API_KEY 与 BING_CUSTOM_CONFIG_ID")
        return BingBackend(key, cfg)
    if SEARCH_BACKEND == "searxng":
        base = os.getenv("SEARXNG_BASE_URL", "http://localhost:8080")
        return SearXNGBackend(base)
    # 默认 Tavily
    key = os.getenv("TAVILY_API_KEY", "")
    if not key:
        raise ValueError("Tavily 后端需要 TAVILY_API_KEY 环境变量")
    return TavilyBackend(key)


# ---------------------------------------------------------------------------
# 对外工具入口
# ---------------------------------------------------------------------------
class WebSearchTool:
    """
    智能体工具：web_search
    用法：
        tool = WebSearchTool()
        payload = tool.run({"query": "今天北京天气", "max_results": 5})
        # payload["text"] 为给大模型的文本上下文；payload["results"] 为结构化结果
    """

    name = "web_search"
    description = (
        "搜索互联网获取实时信息，用于回答天气、新闻、最新数据、公开事实等问题。"
        "当问题涉及当前时间之后的信息或需要联网核实时使用。"
    )

    def __init__(self, backend: Optional[_BaseBackend] = None):
        self.backend = backend or _build_backend()

    def run(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        query = str(arguments.get("query", "")).strip()
        if not query:
            return {"error": "query 不能为空"}

        max_results = int(arguments.get("max_results", MAX_RESULTS_DEFAULT))
        max_results = max(1, min(max_results, 10))

        if not _limiter.allow():
            return {
                "error": f"请求过于频繁，每分钟最多 {RATE_LIMIT_PER_MINUTE} 次，请稍后再试"
            }

        cache_key = _hash_key(query, max_results, self.backend.name)
        cached = _cache.get(cache_key)
        if cached:
            logger.info("命中缓存: %s", query)
            return {"results": [r.to_dict() for r in cached], "text": _to_text(cached), "cached": True}

        try:
            results = self.backend.search(query, max_results)
        except Exception as exc:  # noqa: BLE001
            logger.exception("搜索失败: %s", exc)
            return {"error": f"搜索失败: {exc}"}

        _cache.set(cache_key, results)
        logger.info("搜索完成: %s -> %d 条结果", query, len(results))
        return {
            "query": query,
            "results": [r.to_dict() for r in results],
            "text": _to_text(results),
            "backend": self.backend.name,
            "cached": False,
        }


# ---------------------------------------------------------------------------
# 注册示例（接入你的工具注册中心时的参考）
# ---------------------------------------------------------------------------
REGISTER_EXAMPLE = {
    "name": "web_search",
    "description": WebSearchTool.description,
    "class": "web_search_tool.WebSearchTool",
    "parameters": {
        "query": {"type": "string", "required": True, "description": "搜索关键词或问题"},
        "max_results": {"type": "integer", "required": False, "default": 5},
    },
    "trigger_intents": ["天气", "新闻", "实时信息", "最新数据", "联网搜索"],
    "requires_network": True,
}


# ---------------------------------------------------------------------------
# 自测（开发阶段直接运行：python web_search_tool.py 今天北京天气）
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys

    test_query = sys.argv[1] if len(sys.argv) > 1 else "今天北京天气"
    tool = WebSearchTool()
    out = tool.run({"query": test_query})
    if "error" in out:
        print("ERROR:", out["error"])
    else:
        print(out["text"])
