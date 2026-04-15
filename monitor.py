import argparse
import json
import random
import re
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

import cloudscraper
import yaml
from bs4 import BeautifulSoup
from fake_useragent import UserAgent

BASE_URL = "https://exhentai.org/"
CONFIG_FILE = Path(__file__).parent / "config.yaml"
STATE_FILE = Path(__file__).parent / "state.json"


def load_config():
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_state():
    if STATE_FILE.exists():
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def build_url(query):
    return BASE_URL + "?f_cats=984&f_search=" + urllib.parse.quote(query)


def log(message):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {message}")


def extract_first_gallery(html):
    """从搜索结果页面提取第一个画廊的 ID 和 URL。"""
    soup = BeautifulSoup(html, "lxml")

    # 缩略图模式：div.gl1t > a，列表模式：div.gl2e > a，均匹配 href="/g/ID/TOKEN/"
    link = soup.select_one("div.gl1t a, div.gl2e a, table.itg td.glname a")
    if link:
        href = link.get("href", "")
        m = re.search(r"/g/(\d+)/", href)
        if m:
            gallery_id = m.group(1)
            # 补全为完整 URL
            full_url = href if href.startswith("http") else BASE_URL.rstrip("/") + href
            return gallery_id, full_url

    return None, None


def check_search(scraper, ua, name, query, state, quiet=False):
    """检查单个搜索词。quiet=True 时只打印更新和错误，跳过无更新/初始化提示。"""
    url = build_url(query)
    headers = {"User-Agent": ua.random}

    try:
        resp = scraper.get(url, headers=headers, timeout=30)
    except Exception as e:
        log(f"[{name}] 请求失败: {e}")
        return

    if resp.status_code != 200:
        log(f"[{name}] HTTP {resp.status_code}，跳过")
        return

    gallery_id, gallery_url = extract_first_gallery(resp.text)

    if gallery_id is None:
        # 可能 Cookie 失效，返回了登录页或 sad panda 页
        if "sadpanda" in resp.text.lower() or len(resp.text) < 500:
            log(f"[{name}] 疑似 Cookie 失效或被拦截，请检查 config.yaml 中的 Cookie")
        else:
            log(f"[{name}] 未能解析到画廊列表，页面结构可能已变化")
        return

    prev_id = state.get(name)

    if prev_id is None:
        if not quiet:
            log(f"[{name}] 初始化状态，当前首条: {gallery_url}")
        state[name] = gallery_id
    elif gallery_id != prev_id:
        log(f"[{name}] *** 发现新内容! *** {gallery_url}")
        state[name] = gallery_id
    else:
        if not quiet:
            log(f"[{name}] 无更新")


def run_once(config, state, quiet=False):
    ua = UserAgent()
    scraper = cloudscraper.create_scraper()
    scraper.cookies.update(config["cookies"])

    for search in config["searches"]:
        check_search(scraper, ua, search["name"], search["query"], state, quiet=quiet)
        # 搜索词之间随机短暂延迟，降低被检测概率
        time.sleep(random.uniform(1, 3))

    save_state(state)


def main():
    parser = argparse.ArgumentParser(description="exhentai 监控")
    parser.add_argument(
        "--once",
        action="store_true",
        help="仅查询一次后退出，只输出有更新或出错的条目",
    )
    args = parser.parse_args()

    if args.once:
        config = load_config()
        state = load_state()
        run_once(config, state, quiet=True)
        return

    log("exhentai 监控启动")
    log(f"配置文件: {CONFIG_FILE}")

    while True:
        # 每轮重新读取配置，方便运行中修改 Cookie 或搜索词
        config = load_config()
        state = load_state()
        interval = config.get("interval_minutes", 30)

        log(f"开始新一轮检查（共 {len(config['searches'])} 个搜索词）")
        run_once(config, state)
        log(f"本轮完成，{interval} 分钟后下次检查。按 Ctrl+C 退出。")
        time.sleep(interval * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("监控已停止")
