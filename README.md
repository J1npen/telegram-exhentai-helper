# telegram-exhentai-helper

监控 exhentai.org 的搜索结果，当订阅的搜索词出现新画廊时发送通知。支持命令行轮询和 Telegram Bot 两种使用方式。

## 功能

- 按配置的间隔轮询任意数量的搜索词
- 通过对比最新画廊 ID 检测更新
- Telegram Bot 支持多用户，每位用户独立管理 Cookie、搜索词和轮询间隔
- 中文 / 英文双语界面
- 自动检测 sad panda（Cookie 失效），并通知用户

## 项目结构

```
monitor.py        # 命令行轮询工具
bot.py            # Telegram Bot
config.yaml       # 命令行工具配置（已被 .gitignore 忽略）
state.json        # 命令行工具状态（已被 .gitignore 忽略）
users_data.json   # Bot 用户数据（已被 .gitignore 忽略）
.env              # 环境变量（已被 .gitignore 忽略）
.env.example      # 环境变量模板
requirements.txt
```

## 安装

需要 **Python 3.10+**。

```bash
python -m venv venv

# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate

pip install -r requirements.txt
```

---

## 命令行工具（`monitor.py`）

### 配置

新建 `config.yaml`（已被 `.gitignore` 忽略，不会提交）：

```yaml
interval_minutes: 30

cookies:
  ipb_member_id: "你的 member id"
  ipb_pass_hash: "你的 pass hash"
  yay: "louder"
  igneous: "你的 igneous"

searches:
  - name: "画师名"
    query: 'artist:"name$"'
  - name: "上传者"
    query: 'uploader:"username$"'
```

> `name` 字段同时作为 `state.json` 的键。重命名条目会重置该条目的追踪状态。

### 运行

```bash
# 持续轮询（每轮重新读取 config.yaml，修改配置无需重启）
python monitor.py

# 仅检查一次，只输出有更新的条目
python monitor.py --once
```

---

## Telegram Bot（`bot.py`）

### 配置 Bot Token

复制 `.env.example` 为 `.env`，填入从 [@BotFather](https://t.me/BotFather) 获取的 Token：

```bash
cp .env.example .env
```

```dotenv
BOT_TOKEN=你的-telegram-bot-token
```

### 启动

```bash
python bot.py
```

### Bot 命令

| 命令 | 说明 |
|---|---|
| `/setcookies` | 4 步引导式设置 exhentai Cookie |
| `/cookies` | 查看 Cookie 设置状态 |
| `/setinterval <分钟>` | 设置轮询间隔（5–1440），监控中立即生效 |
| `/searches` | 列出所有搜索条目（含序号） |
| `/add <名称> \| <查询词>` | 添加搜索 |
| `/del <序号或名称>` | 删除搜索 |
| `/rename <序号或名称> \| <新名称>` | 重命名搜索 |
| `/editquery <序号或名称> \| <新查询词>` | 修改搜索查询词 |
| `/startmon` | 启动后台监控 |
| `/stopmon` | 停止后台监控 |
| `/check` | 立即执行一次检查 |
| `/status` | 查看当前状态 |
| `/setlang` | 切换语言（中文 / English） |
| `/cancel` | 取消当前操作 |

发现新画廊时，Bot 会发送该搜索条目的查询词（等宽格式），点击即可复制。

---

## 注意事项

- `config.yaml`、`state.json`、`users_data.json`、`.env` 均已加入 `.gitignore`，不会被提交。
- Bot 重启后会自动恢复所有正在监控的用户任务。
- 使用 [cloudscraper](https://github.com/VeNoMouS/cloudscraper) 发起请求，并随机轮换 `User-Agent`。
- 每轮每条搜索之间有 1–3 秒随机延迟，降低被拦截概率。
