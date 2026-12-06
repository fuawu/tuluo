-- 第 9–10 周分片实验的物理表结构。
-- 同一份 DDL 会建在 tuluo_single、tuluo_shard0/1/2 上。
-- 只保留实验需要的字段；source_id 是为“换分片键”对照准备的冗余列。

CREATE TABLE IF NOT EXISTS events (
    id BIGINT NOT NULL,
    title VARCHAR(512) NOT NULL,
    summary TEXT NOT NULL,
    category_id BIGINT NOT NULL,
    first_seen_at DATETIME(6) NOT NULL,
    salience DOUBLE NOT NULL,
    milestone_state VARCHAR(16) NOT NULL,
    source_id BIGINT NOT NULL,
    created_at DATETIME(6) NOT NULL,
    PRIMARY KEY (id),
    KEY idx_events_time (first_seen_at, id),
    KEY idx_events_salience (salience),
    KEY idx_events_state (milestone_state),
    KEY idx_events_source (source_id),
    KEY idx_events_category (category_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS event_topics (
    id BIGINT NOT NULL,
    event_id BIGINT NOT NULL,
    topic_id BIGINT NOT NULL,
    first_seen_at DATETIME(6) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uniq_event_topic (event_id, topic_id),
    KEY idx_event_topics_topic_time (topic_id, first_seen_at, event_id),
    KEY idx_event_topics_event (event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
