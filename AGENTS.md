# 给 AI 编程助手的规则

这个仓库由三个大三学生 + AI 助手共同维护。以下规则不是风格偏好，是踩过坑之后定下的硬约束。生成或修改代码前先读一遍。

## 一、主键（违反 = 第 9 周要重写数据层）

- 所有业务表的主键必须是雪花 ID：继承 `core.models.SnowflakeModel`，或显式写
  `id = models.BigIntegerField(primary_key=True, default=next_id, editable=False)`。
- **禁止 AUTO_INCREMENT**（分片后两个库会撞 ID）。
- **禁止 UUID**（索引体积大、乱序插入导致 InnoDB 页分裂）。
- 新增模型别忘了在 `core/admin.py` 注册。

## 二、外键（违反 = 分片后建表失败）

- 所有 ForeignKey 必须带 `db_constraint=False`，数据库层面不建 FOREIGN KEY 约束。
- 引用完整性由应用层保证，不在 SQL 里指望级联删除。
- 同一分片内的 JOIN 可以写；跨分片的 JOIN 不能写。遇到「要 JOIN 大表」的需求，先问能不能把字段冗余过去。

## 三、时间

- 所有 DateTimeField 存 UTC，写 `timezone.now()`，**不要用 `datetime.now()`**（naive datetime 会让 Django 报警告，且跨时区比较出错）。
- 对外输出时间一律 ISO 8601 + Z 后缀，例如 `2026-12-05T13:00:00Z`。
- 展示时区转换只发生在模板层。

## 四、分页

- 列表接口一律游标分页：`WHERE sort_key < :cursor ORDER BY sort_key DESC LIMIT :n`。
- **禁止 `LIMIT n OFFSET m`**：OFFSET 在分片下会退化成「每个分片各取 n+m 条再归并」。

## 五、依赖与配置

- 加依赖用 `uv add <包>`，不要手改 pyproject.toml 里的版本号。
- 配置读 `.env`，不要写死在代码里；新增环境变量要同步更新 `.env.example`。
- 国内网络：pip/uv 走清华镜像，模型权重走 HF_ENDPOINT=https://hf-mirror.com。

## 六、提交前必须

```bash
uv run ruff check .
uv run python manage.py makemigrations --check --dry-run
uv run pytest
```

三条都过才开 PR。CI 红了不许合并。

## 七、不要做的事

- 不要手写 migration 文件，用 `makemigrations` 生成。
- 不要为了让 CI 变绿而删测试或加 `--no-verify`。
- 不要引入新框架（FastAPI、React、Celery 等）。当前栈是 Django 5.2 LTS + MySQL + HTMX，有争议先写 ADR。
- 不要重构没让你改的文件。
- 不要复制网上的整段代码而不写清来源。

## 八、文档

- 做了影响别人工作方式的决定（换数据库、换分页策略、改表结构），在 `docs/adr/` 补一条 ADR。
- 改了接口字段，同步更新 `docs/contract.md`。
