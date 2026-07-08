"""Repository tests: schema migration idempotency and the
create_running -> finish/fail lifecycle. Uses the temp_db fixture from
conftest.py, so every test runs against its own throwaway SQLite file.
"""
from __future__ import annotations

from app.repositories import analysis_repository


def test_init_db_is_idempotent(temp_db):
    # temp_db already ran init_db() once; running it again must not raise
    # (the migration checks existing columns before ALTER TABLE).
    analysis_repository.init_db()
    analysis_repository.init_db()


def test_create_running_appears_in_list_recent(temp_db):
    new_id = analysis_repository.create_running(
        market="us", symbols=["AAPL"], strategy="trend_following", model="haiku", trigger="manual",
    )

    rows = analysis_repository.list_recent()
    row = next(r for r in rows if r["id"] == new_id)

    assert row["status"] == "running"
    assert "result" not in row  # list_recent omits the (potentially large) result column


def test_finish_marks_succeeded_with_result_and_cost(temp_db):
    new_id = analysis_repository.create_running(
        market="us", symbols=["AAPL"], strategy="trend_following", model="haiku", trigger="manual",
    )

    analysis_repository.finish(new_id, result="# done", cost_usd=0.02)

    row = analysis_repository.get(new_id)
    assert row.status == "succeeded"
    assert row.result == "# done"
    assert row.cost_usd == 0.02


def test_fail_marks_failed_with_error(temp_db):
    new_id = analysis_repository.create_running(
        market="us", symbols=["AAPL"], strategy="trend_following", model="haiku", trigger="manual",
    )

    analysis_repository.fail(new_id, "boom")

    row = analysis_repository.get(new_id)
    assert row.status == "failed"
    assert row.error == "boom"


def test_fail_stale_running_clears_running_rows(temp_db):
    running_id = analysis_repository.create_running(
        market="us", symbols=["AAPL"], strategy="trend_following", model="haiku", trigger="manual",
    )
    finished_id = analysis_repository.create_running(
        market="us", symbols=["AAPL"], strategy="trend_following", model="haiku", trigger="manual",
    )
    analysis_repository.finish(finished_id, result="# ok", cost_usd=0.01)

    updated_count = analysis_repository.fail_stale_running()

    assert updated_count == 1
    stale_row = analysis_repository.get(running_id)
    assert stale_row.status == "failed"
    assert stale_row.error == "伺服器重啟,分析中斷"
    # Already-finished rows must be left untouched.
    finished_row = analysis_repository.get(finished_id)
    assert finished_row.status == "succeeded"
