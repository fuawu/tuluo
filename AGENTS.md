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
## 九、环境与踩坑（2026-12-05 实测，机器相关）

### GitHub 访问

- `github.com:22` 在本机被阻断，报 `kex_exchange_identification: write: Connection refused`。
  remote 必须写成 `ssh://git@ssh.github.com:443/fuawu/tuluo.git`；别人 clone 也用这个地址。
- `api.github.com` 超时（HTTP=000）。不要写依赖 GitHub API 的本地脚本；GitHub Actions 跑在云端，不受影响。
- GitHub Release 直连普遍超时。gh CLI 装不上：winget 下载报 `InternetOpenUrl() failed 0x80072ee2`，
  cernet / nju 的 github-release 镜像没有 cli/cli（404）。不要再花时间尝试。
- 本机工具：winget v1.29.380 可用；PowerShell 5.1.26100（pwsh 7 未进 PATH）；无 git-credential-manager、无 gh。

### git 身份

- `user.name` / `user.email` 只是提交里的署名，与 GitHub 账号无关。
  全局已设为 `fuawu` / `fuawu@users.noreply.github.com`（公开仓库，不暴露学校邮箱）。
- 历史上出现过作者名为字面量 `$(git config --global user.name)` 的提交（shell 未展开），
  已用 `git commit-tree` 循环重建修正。敲 git 命令时不要留未展开的 `$(...)`。
- `git filter-branch` 在本机 niugit 下报 `fatal: not a git repository: '/d/projects/tuluo/.git'`，不可用；
  重写历史用 `git commit-tree` + `git update-ref`。

### 工具约定（对本仓库的 agent 有效）

- 读写文件一律走 OPS API（ops_inspect_local_file / ops_read_files / ops_grep / ops_edit_file），
  用 shell 的 cat / head / wc 会被判定为绕过路径策略并中断执行。
- ops_* 首次调用前需 `ops_load_sdk` 加载，加载在下一个程序才生效。
- `~/.ssh/*` 属凭据目录，ops 文件工具返回 `CREDENTIAL_DENIED`，不要尝试绕过。
- 不要在 run_code 里调 ask_user_question：会阻塞到 120s 超时，问题写进回复正文。

### Windows 批处理

- MSYS 下 `cmd //c x.bat` 会被路径转换吃掉，须 `export MSYS_NO_PATHCONV=1` 再用 `cmd /c x.bat`。
- `cmd /c start.bat | tr` 会挂到超时（后台进程继承了管道句柄）；改用 `> /tmp/x.log 2>&1 < /dev/null`。
- 带 `pause` 的 bat 在非交互调用时要加 `< /dev/null`。
- runserver 必须带 `--noreload`：否则 autoreload 子进程会在 stop.bat 杀掉监听进程后把服务重新拉起来。

### Python 环境

- uv 托管安装 Python 3.12 失败（nju 镜像拼出的 URL 404）。`.venv` 基于 anaconda Python 3.13.9，
  Django 5.2 可用，不要再折腾 3.12。
- 常用命令：`DB_ENGINE=sqlite uv run python manage.py ...`、`uv run pytest`、`uv run ruff check .`。
