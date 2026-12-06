# 接口契约

三个人并行开发，字段名对不上就会互相返工。任何一条改动先改这里，再改代码。

## 通用约定

- **时间**：ISO 8601，UTC，带 Z 后缀。示例 `2026-12-05T13:00:00Z`。不要传本地时间、不要传时间戳数字。
- **ID**：一律当字符串传输。雪花 ID 是 64 位整数，JavaScript 的 Number 只有 53 位安全整数，直接用数字会在前端丢精度。
- **分页**：只能游标分页，不接受 page/page_size。

返回体固定形状：

```json
{
  "items": [],
  "next_cursor": "1798765432109875200",
  "has_more": true
}
```

- `items`：本页数据
- `next_cursor`：传给下一次请求的 `cursor` 参数；`has_more` 为 false 时忽略
- 字段名一律 snake_case

## 错误形状

```json
{ "error": { "code": "invalid_cursor", "message": "游标无法解析" } }
```

HTTP 状态码照常使用：400 参数错、404 不存在、500 服务端异常。错误信息写给开发者看，不要给用户看。

## GET /api/events

事件列表，按 `first_seen_at` 倒序。

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| cursor | string | 上一页返回的 next_cursor，首页不传 |
| limit | int | 默认 20，最大 50 |
| topic | string | 专业/维度 slug，可选 |
| milestone_only | bool | 只要里程碑，可选 |

单条结构：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | string | 事件 ID |
| title | string | 标题 |
| summary | string | 摘要，可为空串 |
| topics | array | `[{"slug": "ai", "name": "人工智能", "kind": "domain"}]` |
| first_seen_at | string | 首次出现时间 |
| salience | number | 重要度 0–1 |
| is_milestone | bool | 是否里程碑 |
| source_count | int | 非社区原发域名数（按 URL host 去重），可信度展示用 |

## GET /api/events/{id}

单条事件详情，在上面的字段基础上增加：

| 字段 | 类型 | 说明 |
|---|---|---|
| articles | array | 相关原始条目，每项含 `title / url / source_name / published_at` |

注意：`url` 是跳转原文的地址，我们**不转载全文**。`source_count` 排除社区帖；同一原发域名被 HN / TechCrunch 等渠道同时转发只算一个。事件详情里的 `articles` 每项新增 `publisher_domain`（string，可能为空串）与 `is_community`（bool）。

## GET /api/me/interests

需要登录。返回当前用户的兴趣权重。

```json
{ "items": [ { "topic": "ai", "name": "人工智能", "kind": "domain", "score": 1.0 } ] }
```

## 尚未定义（等做到再补）

- 用户注册 / 登录接口（先用 Django 自带 session，不上 JWT）
- 收藏
- 推送结果接口
