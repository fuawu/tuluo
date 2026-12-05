"""雪花 ID：全局唯一、趋势递增的 64 位整数主键。

为什么不用 AUTO_INCREMENT：第 9 周要把 events 拆到两个物理库，
两边都从 1 开始自增必然撞车；而且改主键等于重写所有引用它的地方。

为什么不用 UUID：36 字符字符串 vs 8 字节整数，索引体积三倍多；
更麻烦的是 UUID 乱序，InnoDB 聚簇索引会频繁页分裂，写入变慢。

结构（共 63 位，留 1 位符号位）：
  41 位毫秒时间戳 | 10 位节点号 | 12 位序列号
时间戳起点定在 2024-01-01，够用 69 年。

SNOWFLAKE_NODE_ID 必须在每人机器上不同（1/2/3），否则可能撞 ID。
"""

import os
import threading
import time

EPOCH_MS = 1704067200000  # 2024-01-01T00:00:00Z
SEQ_BITS = 12
NODE_BITS = 10
SEQ_MASK = (1 << SEQ_BITS) - 1
NODE_ID = int(os.getenv("SNOWFLAKE_NODE_ID", "1")) & ((1 << NODE_BITS) - 1)

_lock = threading.Lock()
_last_ms = 0
_seq = 0


def next_id() -> int:
    """生成下一个 ID。线程安全、单调递增。"""
    global _last_ms, _seq
    with _lock:
        now = int(time.time() * 1000)
        if now < _last_ms:
            # 系统时钟被往回调了：冻结在当前毫秒继续发号，保证单调
            now = _last_ms
        if now == _last_ms:
            _seq = (_seq + 1) & SEQ_MASK
            if _seq == 0:
                # 本毫秒序列号用尽，等到下一毫秒
                while int(time.time() * 1000) <= _last_ms:
                    time.sleep(0.0005)
                now = int(time.time() * 1000)
                _last_ms = now
        else:
            _seq = 0
            _last_ms = now
        return ((now - EPOCH_MS) << (SEQ_BITS + NODE_BITS)) | (NODE_ID << SEQ_BITS) | _seq
