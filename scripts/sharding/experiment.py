#!/usr/bin/env python
"""第 9–10 周：1000 万条合成 events 的单机 vs ShardingSphere 分片实验。

子命令：
  init   建立 tuluo_single 与 tuluo_shard0/1/2，建表并授权
  load   生成并装载合成数据（默认 1000 万条 events）
  bench  在单机库与 Proxy 逻辑库上跑同一组查询，输出 JSON

需要环境变量：
  SHARDING_ROOT_PASSWORD  MySQL root 密码（只用于 init）
  SHARDING_DB_PASSWORD    业务用户 ss 的密码（必填）
  SHARDING_PROXY_PASSWORD Proxy root 密码，默认 root
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pymysql

HERE = Path(__file__).resolve().parent
SCHEMA = HERE / "schema.sql"

BASE_ID = 7_000_000_000_000_000
WRITE_BASE_ID = 8_000_000_000_000_000
BASE_TIME = datetime(2025, 1, 1)
EVENT_INTERVAL_SECONDS = 3
TOPIC_COUNT = 55

SINGLE = (3306, "tuluo_single")
SHARDS = [(3306, "tuluo_shard0"), (3307, "tuluo_shard1"), (3308, "tuluo_shard2")]
PROXY = (3311, "tuluo_shard")  # 3309 留给其他项目

SUBJECTS = (
    "AI model release",
    "robot deployment",
    "chip supply",
    "energy storage",
    "satellite launch",
    "biomedical device",
    "materials discovery",
    "industrial software",
    "autonomous vehicle",
    "quantum experiment",
)

EVENT_INSERT = """
INSERT INTO events
(id, title, summary, category_id, first_seen_at, salience,
 milestone_state, source_id, created_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

TOPIC_INSERT = """
INSERT INTO event_topics (id, event_id, topic_id, first_seen_at)
VALUES (%s, %s, %s, %s)
"""


def env_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def db_password() -> str:
    value = os.getenv("SHARDING_DB_PASSWORD")
    if not value:
        raise SystemExit("缺少 SHARDING_DB_PASSWORD")
    return value


def proxy_password() -> str:
    return os.getenv("SHARDING_PROXY_PASSWORD", "root")


def connect(
    port: int,
    database: str | None,
    user: str,
    password: str,
    *,
    autocommit: bool = True,
) -> pymysql.connections.Connection:
    return pymysql.connect(
        host="127.0.0.1",
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        autocommit=autocommit,
        connect_timeout=10,
        read_timeout=900,
        write_timeout=900,
    )


def event_values(event_id: int, index: int) -> tuple[Any, ...]:
    subject = SUBJECTS[index % len(SUBJECTS)]
    first_seen = BASE_TIME + timedelta(seconds=index * EVENT_INTERVAL_SECONDS)
    created_at = first_seen + timedelta(seconds=60)
    if index % 97 == 0:
        state = "confirmed"
    elif index % 31 == 0:
        state = "candidate"
    else:
        state = "none"
    # 75% 的合成数据来自一个“大源”，用来验证按 source_id 分片会热点。
    bucket = index % 100
    if bucket < 75:
        source_id = 1
    elif bucket < 85:
        source_id = 2
    elif bucket < 90:
        source_id = 3
    elif bucket < 95:
        source_id = 4
    else:
        source_id = 5
    title = f"Synthetic {subject} event {index:09d}"
    summary = f"Generated benchmark event {index}; used only for sharding measurements."
    return (
        event_id,
        title,
        summary,
        index % 20 + 1,
        first_seen,
        round((index * 37 % 1000) / 1000.0, 4),
        state,
        source_id,
        created_at,
    )


def event_rows(index: int) -> tuple[tuple[Any, ...], list[tuple[Any, ...]]]:
    event_id = BASE_ID + index
    event = event_values(event_id, index)
    first_seen = event[4]
    topics = []
    for offset in range(2):
        topic_id = (index * 13 + offset * 17) % TOPIC_COUNT + 1
        topics.append((event_id * 2 + offset, event_id, topic_id, first_seen))
    return event, topics


def schema_statements() -> list[str]:
    raw = SCHEMA.read_text(encoding="utf-8")
    return [part.strip() for part in raw.split(";") if part.strip()]


def init_databases() -> None:
    root_password = os.getenv("SHARDING_ROOT_PASSWORD")
    if not root_password:
        raise SystemExit("缺少 SHARDING_ROOT_PASSWORD")
    targets = [SINGLE, *SHARDS]
    for port, database in targets:
        root = connect(port, None, "root", root_password)
        with root.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cur.execute(
                "CREATE USER IF NOT EXISTS 'ss'@'%%' IDENTIFIED BY %s",
                (db_password(),),
            )
            cur.execute(f"GRANT ALL PRIVILEGES ON `{database}`.* TO 'ss'@'%'")
        root.commit()
        root.select_db(database)
        with root.cursor() as cur:
            for statement in schema_statements():
                cur.execute(statement)
        root.commit()
        root.close()
        print(f"initialized {database} on port {port}")


def truncate_all(conns: list[pymysql.connections.Connection]) -> None:
    for conn in conns:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE event_topics")
            cur.execute("TRUNCATE TABLE events")
        conn.commit()


def load_data(rows: int, batch_size: int, fresh: bool) -> None:
    single = connect(*SINGLE, "ss", db_password(), autocommit=False)
    shards = [connect(port, db, "ss", db_password(), autocommit=False) for port, db in SHARDS]
    conns = [single, *shards]
    if fresh:
        truncate_all(conns)
        print("truncated all target tables")

    started = time.perf_counter()
    for start in range(0, rows, batch_size):
        stop = min(start + batch_size, rows)
        all_events: list[tuple[Any, ...]] = []
        all_topics: list[tuple[Any, ...]] = []
        shard_events: list[list[tuple[Any, ...]]] = [[], [], []]
        shard_topics: list[list[tuple[Any, ...]]] = [[], [], []]
        for index in range(start, stop):
            event, topics = event_rows(index)
            all_events.append(event)
            all_topics.extend(topics)
            shard = event[0] % 3
            shard_events[shard].append(event)
            shard_topics[shard].extend(topics)

        with single.cursor() as cur:
            cur.executemany(EVENT_INSERT, all_events)
            cur.executemany(TOPIC_INSERT, all_topics)
        single.commit()

        for shard, conn in enumerate(shards):
            if not shard_events[shard]:
                continue
            with conn.cursor() as cur:
                cur.executemany(EVENT_INSERT, shard_events[shard])
                cur.executemany(TOPIC_INSERT, shard_topics[shard])
            conn.commit()

        done = stop
        if done % (batch_size * 10) == 0 or done == rows:
            elapsed = time.perf_counter() - started
            rate = done / elapsed if elapsed else 0.0
            print(f"loaded {done:,}/{rows:,} rows in {elapsed:.1f}s ({rate:,.0f} rows/s)")

    for conn in conns:
        conn.close()
    print(f"load complete: {rows:,} events + {rows * 2:,} event_topics per copy")


def scalar(conn: pymysql.connections.Connection, sql: str) -> int:
    with conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()
    return int(row[0]) if row else 0


def pct(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(fraction * len(ordered))) - 1))
    return ordered[index]


def stats(times_ms: list[float], row_count: int) -> dict[str, Any]:
    return {
        "repeat": len(times_ms),
        "rows": row_count,
        "p50_ms": round(statistics.median(times_ms), 3),
        "p95_ms": round(pct(times_ms, 0.95), 3),
        "min_ms": round(min(times_ms), 3),
        "max_ms": round(max(times_ms), 3),
    }


def timed_query(
    conn: pymysql.connections.Connection,
    sql: str,
    params: Callable[[], tuple[Any, ...]],
    repeat: int,
    warmup: int,
) -> dict[str, Any]:
    for _ in range(warmup):
        with conn.cursor() as cur:
            cur.execute(sql, params())
            cur.fetchall()
    times_ms = []
    row_count = 0
    for _ in range(repeat):
        started = time.perf_counter()
        with conn.cursor() as cur:
            cur.execute(sql, params())
            result = cur.fetchall()
        times_ms.append((time.perf_counter() - started) * 1000)
        row_count = len(result)
    return stats(times_ms, row_count)


def topic_query(conn: pymysql.connections.Connection, topic_id: int) -> tuple[list[int], int]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT event_id FROM event_topics WHERE topic_id = %s "
            "ORDER BY first_seen_at DESC LIMIT 20",
            (topic_id,),
        )
        ids = [int(row[0]) for row in cur.fetchall()]
    if not ids:
        return [], 0
    placeholders = ",".join(["%s"] * len(ids))
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, title, first_seen_at FROM events "
            f"WHERE id IN ({placeholders})",
            tuple(ids),
        )
        rows = cur.fetchall()
    return ids, len(rows)


def timed_redundant(
    conn: pymysql.connections.Connection, topic_id: int, repeat: int = 3
) -> dict[str, Any]:
    for _ in range(1):
        topic_query(conn, topic_id)
    times_ms = []
    row_count = 0
    for _ in range(repeat):
        started = time.perf_counter()
        _, row_count = topic_query(conn, topic_id)
        times_ms.append((time.perf_counter() - started) * 1000)
    return stats(times_ms, row_count)


def timed_write(
    conn: pymysql.connections.Connection, repeat: int = 3, count: int = 200
) -> dict[str, Any]:
    times_ms = []
    for round_index in range(repeat):
        rows = []
        ids = []
        for offset in range(count):
            index = round_index * 1000 + offset
            event_id = WRITE_BASE_ID + index
            rows.append(event_values(event_id, index))
            ids.append(event_id)
        started = time.perf_counter()
        with conn.cursor() as cur:
            cur.executemany(EVENT_INSERT, rows)
        conn.commit()
        placeholders = ",".join(["%s"] * len(ids))
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM events WHERE id IN ({placeholders})", tuple(ids))
        conn.commit()
        times_ms.append((time.perf_counter() - started) * 1000)
    result = stats(times_ms, count)
    result["rows_per_sec"] = round(count / (statistics.median(times_ms) / 1000), 1)
    return result


def source_summary(conn: pymysql.connections.Connection) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute("SELECT source_id, COUNT(*) FROM events GROUP BY source_id ORDER BY source_id")
        rows = cur.fetchall()
    counts = {str(int(row[0])): int(row[1]) for row in rows}
    hypothetical = [0, 0, 0]
    for source, count in counts.items():
        hypothetical[int(source) % 3] += count
    return {"by_source": counts, "if_sharded_by_source_mod_3": hypothetical}


def bench_target(
    conn: pymysql.connections.Connection,
    rows: int,
    no_write: bool,
) -> dict[str, Any]:
    rng = random.Random(7)
    midpoint = BASE_TIME + timedelta(seconds=(rows // 2) * EVENT_INTERVAL_SECONDS)
    result: dict[str, Any] = {}

    result["point_lookup"] = timed_query(
        conn,
        "SELECT id, title, first_seen_at FROM events WHERE id = %s",
        lambda: (BASE_ID + rng.randrange(rows),),
        40,
        5,
    )
    result["timeline_first_page"] = timed_query(
        conn,
        "SELECT id, title, first_seen_at FROM events "
        "ORDER BY first_seen_at DESC, id DESC LIMIT 20",
        lambda: (),
        15,
        3,
    )
    result["timeline_cursor_page"] = timed_query(
        conn,
        "SELECT id, title, first_seen_at FROM events "
        "WHERE first_seen_at < %s ORDER BY first_seen_at DESC, id DESC LIMIT 20",
        lambda: (midpoint,),
        15,
        3,
    )
    result["topic_join"] = timed_query(
        conn,
        "SELECT e.id, e.title, e.first_seen_at FROM events e "
        "JOIN event_topics et ON et.event_id = e.id "
        "WHERE et.topic_id = %s ORDER BY e.first_seen_at DESC, e.id DESC LIMIT 20",
        lambda: (5,),
        3,
        1,
    )
    result["topic_two_step"] = timed_redundant(conn, 5, 3)
    result["group_by_state"] = timed_query(
        conn,
        "SELECT milestone_state, COUNT(*) FROM events GROUP BY milestone_state",
        lambda: (),
        3,
        1,
    )
    result["deep_offset"] = timed_query(
        conn,
        "SELECT id, title FROM events ORDER BY first_seen_at DESC, id DESC "
        "LIMIT 20 OFFSET 100000",
        lambda: (),
        2,
        1,
    )
    if not no_write:
        result["batch_write_200"] = timed_write(conn, 3, 200)
    return result


def bench(rows: int, no_write: bool, output: Path) -> None:
    single = connect(*SINGLE, "ss", db_password())
    proxy = connect(*PROXY, "root", proxy_password())
    shard_conns = [connect(port, db, "ss", db_password()) for port, db in SHARDS]

    single_count = scalar(single, "SELECT COUNT(*) FROM events")
    proxy_count = scalar(proxy, "SELECT COUNT(*) FROM events")
    shard_counts = [scalar(conn, "SELECT COUNT(*) FROM events") for conn in shard_conns]
    shard_topic_counts = [scalar(conn, "SELECT COUNT(*) FROM event_topics") for conn in shard_conns]
    print(f"single={single_count:,} proxy={proxy_count:,} shards={shard_counts}")

    payload: dict[str, Any] = {
        "meta": {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "rows": rows,
            "single_database": SINGLE[1],
            "shard_databases": [db for _, db in SHARDS],
            "proxy_database": PROXY[1],
            "proxy_port": PROXY[0],
            "notes": "pymysql autocommit; timings include execute + fetchall",
        },
        "counts": {
            "single": single_count,
            "proxy": proxy_count,
            "shards": shard_counts,
            "shard_topics": shard_topic_counts,
        },
        "source": source_summary(single),
        "single_node": bench_target(single, rows, no_write),
        "sharded_proxy": bench_target(proxy, rows, no_write),
    }

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2)[:4000])
    print(f"wrote {output}")

    for conn in [single, proxy, *shard_conns]:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="ShardingSphere single-vs-sharded benchmark")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create databases and tables")

    load_parser = sub.add_parser("load", help="generate and load synthetic data")
    load_parser.add_argument("--rows", type=int, default=10_000_000)
    load_parser.add_argument("--batch", type=int, default=5_000)
    load_parser.add_argument("--fresh", action="store_true")

    bench_parser = sub.add_parser("bench", help="run the query benchmark")
    bench_parser.add_argument("--rows", type=int, default=10_000_000)
    bench_parser.add_argument("--no-write", action="store_true")
    bench_parser.add_argument(
        "--out",
        type=Path,
        default=Path("local/sharding/results.json"),
    )

    args = parser.parse_args()
    if args.command == "init":
        init_databases()
    elif args.command == "load":
        load_data(args.rows, args.batch, args.fresh)
    elif args.command == "bench":
        bench(args.rows, args.no_write, args.out)


if __name__ == "__main__":
    main()
