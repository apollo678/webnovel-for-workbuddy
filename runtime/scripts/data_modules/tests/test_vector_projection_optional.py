# -*- coding: utf-8 -*-
"""语义检索是可选项：未配置 embedding 凭证时必须静默跳过，不能判为失败。

这条约束对应一次真实故障：vector 投影在无 API key 时返回 failed，
导致 postcommit gate 不过、项目阶段掉进 projection_failed、下一章写前闸门拦死。
"""
from __future__ import annotations

from data_modules.chapter_commit_service import ChapterCommitService
from data_modules.vector_projection_writer import VectorProjectionWriter


def _accepted_payload() -> dict:
    return {
        "meta": {"status": "accepted", "chapter": 1},
        "extraction_result": {
            "accepted_events": [
                {
                    "event_type": "character_state_changed",
                    "chapter": 1,
                    "subject": "lin",
                    "payload": {"content": "林凡左手被划伤，简单包扎后继续赶路。"},
                }
            ],
            "entity_deltas": [],
            "summary_text": "林凡受伤后自救，继续前往镇上。",
        },
        "projection_status": {},
    }


def test_writer_skips_when_embed_key_absent(tmp_path, monkeypatch):
    monkeypatch.delenv("EMBED_API_KEY", raising=False)
    result = VectorProjectionWriter(tmp_path).apply(_accepted_payload())
    assert result["applied"] is False
    assert result["reason"] == "not_configured"


def test_writer_still_runs_when_embed_key_present(tmp_path, monkeypatch):
    """配了凭证就不该走跳过分支；这里只验证分支选择，不发真实请求。"""
    monkeypatch.setenv("EMBED_API_KEY", "test-embed-key")
    writer = VectorProjectionWriter(tmp_path)
    assert writer._embed_enabled() is True


def test_commit_service_records_vector_as_skipped(tmp_path, monkeypatch):
    """关键断言：无凭证时 vector 状态是 skipped，而不是 failed。"""
    monkeypatch.delenv("EMBED_API_KEY", raising=False)
    projected = ChapterCommitService(tmp_path).apply_projection_writers(_accepted_payload())
    assert projected["projection_status"]["vector"] == "skipped"
