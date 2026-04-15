# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 虚拟环境

本项目使用 `venv` 目录作为 Python 虚拟环境。运行任何命令前先激活：

```bash
python -m venv venv          # 首次创建
venv\Scripts\activate        # Windows
source venv/bin/activate     # Linux / macOS
```

## 常用命令

```bash
pip install -r requirements.txt   # 安装依赖

python monitor.py                 # 命令行监控（持续轮询）
python monitor.py --once          # 仅查询一次，只输出有更新的条目

python bot.py                     # 启动 Telegram Bot
```

## 架构

项目由两个独立入口组成，共享 `monitor.py` 中的底层 HTML 解析逻辑。

### monitor.py — 命令行监控工具

单文件轮询器，读取 `config.yaml`，将状态持久化至 `state.json`。

**每轮轮询的数据流：**
1. `load_config()` 每轮重新读取 `config.yaml`——修改配置无需重启
2. `build_url(query)` 构造请求 URL（附 `f_cats=984` 分类过滤 + URL 编码的查询词）
3. `check_search()` 通过 `cloudscraper` + 随机 `fake_useragent` 发起请求
4. `extract_first_gallery(html)` 用 BeautifulSoup 解析 HTML，匹配 `div.gl1t a`、`div.gl2e a`、`table.itg td.glname a`（覆盖缩略图/列表/表格三种视图），从 `/g/ID/TOKEN/` href 中提取画廊 ID
5. ID 与 `state.json` 中已记录值对比：不同则打印更新通知，首次运行则静默初始化

**`config.yaml` 结构：**
```yaml
interval_minutes: 30
cookies:
  ipb_member_id: "..."
  ipb_pass_hash: "..."
  yay: "louder"
  igneous: "..."
searches:
  - name: "显示名称"   # 同时作为 state.json 的键
    query: 'artist:"name$"'
```

**`state.json`：** 以 `name`（非 `query`）为键存储最新画廊 ID——重命名搜索条目会重置其状态。

### bot.py — Telegram Bot

基于 `python-telegram-bot` v20+（asyncio）的多用户 Bot，每位用户拥有独立的 cookie、轮询间隔和搜索列表。

**从 monitor.py 复用的函数：**
- `build_url(query)` — 构造搜索 URL
- `extract_first_gallery(html)` — 解析 HTML，返回 `(gallery_id, full_url)`

`check_search()` 未复用（有 stdout 副作用且不返回 URL）。

**用户数据持久化（`users_data.json`）：**
```json
{
  "USER_ID": {
    "chat_id": 123456789,
    "cookies": {"ipb_member_id":"","ipb_pass_hash":"","yay":"","igneous":""},
    "interval_minutes": 30,
    "searches": [{"name":"...", "query":"..."}],
    "state": {"name": "gallery_id"},
    "monitoring": false
  }
}
```

**关键设计点：**
- **阻塞 HTTP 请求** 通过 `run_in_executor` 在线程池中运行，不阻塞 asyncio 事件循环
- **每用户 `asyncio.Lock`**（存储于 `application.bot_data["locks"]`）防止 `/check` 与后台轮询任务并发写 `state` 产生竞态
- **Bot 重启恢复**：`restore_jobs()`（挂载于 `post_init`）读取 `users_data.json`，为所有 `"monitoring": true` 且有 `chat_id` 的用户重新注册 JobQueue 任务
- **Sad panda 检测**：响应体含 `"sadpanda"` 或长度 < 500 字节时判定 cookie 失效，自动停止该用户的监控并发送通知
- **搜索条目解析**：`resolve_search()` 支持按 1-based 索引或名称（大小写不敏感）定位搜索条目；`/del` 同步清理 `state` 中对应键，`/rename` 迁移 `state` 键，`/editquery` 重置 `state` 键

**Bot 命令一览：**

| 命令 | 说明 |
|---|---|
| `/setcookies` | 4 步引导式对话设置 cookie |
| `/cookies` | 显示 cookie 设置状态 |
| `/setinterval <分钟>` | 设置轮询间隔（5–1440），若监控中则立即重启任务 |
| `/searches` | 列出所有搜索条目（含序号） |
| `/add <名称> \| <查询词>` | 添加搜索 |
| `/del <序号或名称>` | 删除搜索 |
| `/rename <序号或名称> \| <新名称>` | 重命名搜索 |
| `/editquery <序号或名称> \| <新查询词>` | 修改搜索查询词 |
| `/startmon` | 启动后台轮询（需已设置 cookie 且有搜索条目） |
| `/stopmon` | 停止后台轮询 |
| `/check` | 立即执行一次检查 |
| `/status` | 显示监控状态、间隔、搜索数量、cookie 状态 |
