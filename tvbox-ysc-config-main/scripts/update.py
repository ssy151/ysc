#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
影视仓 / TVBox 配置自动更新脚本（增强版）
=========================================
在旧版「多源抓取 + 缓存 + 合并」基础上，针对 2026-12 这批订阅的真实结构补强：

1. 多源多备用地址抓取，中文域名 punycode，宽容 JSON 解析（去 BOM / // 注释 / 多段拼接）。
2. 每个订阅的顶层 spider（jar）相对地址按订阅 URL 补全为绝对地址。
3. 每个 csp_ 站点绑定它「所属订阅」的 jar：
   - 站点自带 spider/jar/plugin 字段时优先用站点自己的（相对地址同样补全）；
   - 否则注入该订阅顶层 spider 到站点级 spider 字段。
   这样把 12 个不同 jar 的订阅合成一个单仓时，每个站仍能找到自己的 jar，
   而不是所有 csp_ 站共用第一个订阅的 jar（旧版的核心缺陷）。
4. 站点 ext 为相对路径字符串（如 ./js/s/飞快.json、./libs/hccx/x.json）时补全为绝对 URL。
5. 跨订阅智能去重：
   - 普通采集站按规范化 api 去重；
   - csp_ 站按「类名 + key + ext 指纹 + jar」去重，绝不能只按 api（csp_XBPQ 一个类挂几百个不同站）。
   同指纹保留信息更全的一条（内联 ext 优先于远程 ext 字符串、字段更全者优先）。
6. 聚合单仓剔除脱离本机无效的 127.0.0.1/localhost 代理源与空壳；原始订阅仍逐份存档。
7. 输出：
   - output/<id>.json          每个订阅规范化后的单仓（相对地址已补全，可单独订阅）
   - output/单仓聚合.json       所有成功源合并去重后的标准 TVBox 单仓（阅映 / TVBox 直接填）
   - output/多仓订阅.json       {"urls":[...]} 多仓订阅（支持多仓的客户端用）
   - output/status.json         各源抓取状态
   - output/shield.json         徽章
   - README.md 状态表（STATUS_START/END 标记之间）

兼容 GitHub Actions 与本地手动运行。
用法：python scripts/update.py
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.parse

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(ROOT, "config", "sources.json")
OUTPUT_DIR = os.path.join(ROOT, "output")

# 本仓库固定地址；本地直接运行（无 GITHUB_REPOSITORY/REPO 环境变量）时也能生成正确的订阅 URL。
# GitHub Actions 上会被 GITHUB_REPOSITORY 自动覆盖为同一个值。
DEFAULT_REPO = "oiybu/tvbox-ysc-config"

# 简洁 UA 反而比完整 Chrome UA 更不容易被反爬挑战页拦截（旧版实测结论）
USER_AGENT = "Mozilla/5.0"

TIMEOUT = 45          # 单个地址超时（秒）。个别订阅（如小撒）在国内网络很慢，给足
MAX_RETRIES = 2       # 瞬态错误重试次数
RETRY_BACKOFF = 2     # 重试基础等待秒数
URL_INTERVAL = 0.8    # 同一源多个备用地址之间间隔
SOURCE_INTERVAL = 1.5  # 不同源之间间隔

TVBOX_KEYS = ("sites", "spiders", "lives", "store", "exts", "parses", "flags")
MULTI_KEYS = ("urls", "订阅")

# 聚合单仓里直接剔除的本机代理 host（脱离那台机器就是死链）
LOCAL_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", "::1"}


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def _strip_js_comments(text: str) -> str:
    lines = text.split("\n")
    return "\n".join(ln for ln in lines if not ln.lstrip().startswith("//"))


def parse_json_lenient(text: str):
    text = text.lstrip("\ufeff").strip()
    text = _strip_js_comments(text)
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder(strict=False)
        try:
            obj, _ = decoder.raw_decode(text)
            return obj
        except Exception:
            raise


def idn_encode(url: str) -> str:
    """中文域名转 punycode，避免 DNS 解析失败。"""
    try:
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname or ""
        encoded_host = host.encode("idna").decode("ascii")
        netloc = encoded_host
        if parsed.port:
            netloc = f"{encoded_host}:{parsed.port}"
        return urllib.parse.urlunsplit(
            (parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment)
        )
    except Exception:
        return url


def is_valid_tvbox_config(data) -> bool:
    if not isinstance(data, dict):
        return False
    if any(key in data for key in TVBOX_KEYS):
        return True
    if isinstance(data.get("urls"), list) and data["urls"]:
        return True
    return False


def _should_retry(err: Exception, resp_text_len: int = -1) -> bool:
    if isinstance(err, (requests.exceptions.Timeout, requests.exceptions.ConnectionError)):
        return True
    if isinstance(err, requests.exceptions.HTTPError):
        return False
    if isinstance(err, json.JSONDecodeError):
        return True
    if resp_text_len <= 0:
        return True
    return False


def fetch_config(url: str) -> dict:
    target = idn_encode(url)
    last_err = None
    resp = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(
                target,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json,text/plain,*/*",
                },
                timeout=TIMEOUT,
                allow_redirects=True,
            )
            resp.raise_for_status()
            data = parse_json_lenient(resp.text)
            if not is_valid_tvbox_config(data):
                raise ValueError("返回内容不是 TVBox 配置（缺少 sites/spiders/lives 或 urls 字段）")
            return data
        except Exception as e:  # noqa: BLE001
            last_err = e
            text_len = len(getattr(resp, "text", "") or "") if resp is not None else -1
            if _should_retry(e, text_len) and attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF * attempt * 2
                print(f"      (第 {attempt} 次失败：{e}，{wait}s 后重试)")
                time.sleep(wait)
            else:
                break
    raise last_err


# --------------------------------------------------------------------------- #
# 地址补全 / 规范化
# --------------------------------------------------------------------------- #
def absolutize(value: str, base_url: str) -> str:
    """把相对地址（./x、/x、x）按订阅 URL 补成绝对地址；已是 http(s) 的原样返回。"""
    if not isinstance(value, str):
        return ""
    v = value.strip()
    if not v:
        return ""
    if v.startswith(("http://", "https://")):
        return v
    if not base_url:
        return v
    try:
        return urllib.parse.urljoin(base_url, v)
    except Exception:
        return v


def normalize_spider(raw: str, base_url: str) -> str:
    """规范化 spider 字段：补全相对 jar 地址，保留「地址;md5;hash」三段写法。"""
    if not isinstance(raw, str):
        return ""
    s = raw.strip()
    if not s:
        return ""
    parts = s.split(";")
    jar = absolutize(parts[0].strip(), base_url)
    if not jar:
        return ""
    rest = [p.strip() for p in parts[1:] if p.strip()]
    if rest:
        return jar + ";" + ";".join(rest)
    return jar


def normalize_api(api: str) -> str:
    """普通采集站 api 去重键：去 fragment/query、去尾斜杠、host 小写。"""
    if not isinstance(api, str):
        return ""
    s = api.strip()
    if not s:
        return ""
    try:
        p = urllib.parse.urlsplit(s)
        if not p.scheme:
            return s.rstrip("/").lower()
        host = (p.hostname or "").lower()
        if p.port and not (
            (p.scheme == "http" and p.port == 80)
            or (p.scheme == "https" and p.port == 443)
        ):
            host = f"{host}:{p.port}"
        path = p.path.rstrip("/")
        return f"{p.scheme.lower()}://{host}{path}"
    except Exception:
        return s.split("#")[0].split("?")[0].rstrip("/").lower()


def ext_fingerprint(ext) -> str:
    """csp_ 站点 ext 的稳定指纹：dict 排序序列化；字符串（远程 ext URL）规范化后用原值。"""
    if isinstance(ext, dict):
        return json.dumps(ext, ensure_ascii=False, sort_keys=True)
    if isinstance(ext, str):
        return ext.strip()
    if ext is None:
        return ""
    return json.dumps(ext, ensure_ascii=False, sort_keys=True)


def site_quality(site: dict) -> int:
    """同指纹多条时，判断哪条信息更全：内联 ext 加分、带搜索/筛选开关加分、字段多加分。"""
    score = 0
    ext = site.get("ext")
    if isinstance(ext, dict):
        score += 100 + len(ext)
    elif isinstance(ext, str) and ext.strip():
        score += 40
    for flag in ("searchable", "quickSearch", "filterable"):
        if site.get(flag) in (1, "1", True):
            score += 5
    score += len(site)
    return score


def site_rank(site: dict):
    """同站多份候选的择优排序：先比 jar 来源（站点自带 > 订阅顶层），再比信息完整度。"""
    return (int(site.get("_jarRank", 0) or 0), site_quality(site))


# --------------------------------------------------------------------------- #
# 单订阅规范化（补全相对地址 + 给 csp_ 站绑定 jar）
# --------------------------------------------------------------------------- #
def normalize_subscription(data: dict, source_url: str) -> dict:
    """返回一份可单独订阅的规范化配置：顶层 spider 补全，sites 相对地址补全、csp_ 绑 jar。"""
    out = json.loads(json.dumps(data, ensure_ascii=False))  # 深拷贝，避免改到缓存对象
    root_spider = normalize_spider(str(out.get("spider") or ""), source_url)
    if root_spider:
        out["spider"] = root_spider

    for site in out.get("sites", []) or []:
        if not isinstance(site, dict):
            continue
        site_spider = site.get("spider") or site.get("jar") or site.get("plugin")
        if isinstance(site_spider, list):
            site_spider = site_spider[0] if site_spider else ""
        site_spider = normalize_spider(str(site_spider or ""), source_url)
        api = str(site.get("api") or "").strip()
        if api.lower().startswith("csp_"):
            if site_spider:
                # 站点自带 jar：作者为该站专门配的，优先级最高
                site["spider"] = site_spider
                site["jar"] = site_spider
                site["_jarRank"] = 2
            elif root_spider:
                # 站点没写：绑定所属订阅的顶层 jar（spider/jar 都写，兼容不同客户端）
                site["spider"] = root_spider
                site["jar"] = root_spider
                site["_jarRank"] = 1
            else:
                site["_jarRank"] = 0
        elif site_spider:
            site["spider"] = site_spider

        ext = site.get("ext")
        if isinstance(ext, str) and ext.strip():
            site["ext"] = absolutize(ext.strip(), source_url)

        # JS 源的 api 常写成 ./libs/js/drpy2.min.js 这种相对路径，
        # 不补全的话下游拿不到它是哪个站点的引擎。
        api = site.get("api")
        if isinstance(api, str):
            bare = api.strip()
            if bare.startswith("./") or bare.startswith("../") or bare.startswith("/"):
                site["api"] = absolutize(bare, source_url)

    return out


# --------------------------------------------------------------------------- #
# 跨订阅合并去重
# --------------------------------------------------------------------------- #
def _is_local_proxy(api: str) -> bool:
    try:
        host = (urllib.parse.urlsplit(api).hostname or "").lower()
        return host in LOCAL_HOSTS
    except Exception:
        return False


def merge_configs(fetched):
    """
    fetched: [(sid, name, data, source_url), ...]
    返回合并后的单仓 dict，以及统计 dict。
    """
    if not fetched:
        return None, {}

    _base_sid, base_name, base, _base_url = fetched[0]
    merged = {}
    skip = {"sites", "lives", "parses", "doh", "rules", "flags", "exts", "ads", "spider"}
    for k, v in base.items():
        if k not in skip:
            merged[k] = v
    merged["warningText"] = (
        f"本配置由 {len(fetched)} 个公开订阅自动聚合（含{base_name}等），"
        "每个 csp_ 站点已绑定其所属订阅的 jar，仅供学习交流，请勿商用"
    )

    fallback_spider = ""
    for _sid, _n, data, _u in fetched:
        sp = str(data.get("spider") or "").strip()
        if sp:
            fallback_spider = sp
            break
    if fallback_spider:
        merged["spider"] = fallback_spider

    best = {}
    order = []
    stats = {
        "raw_sites": 0,
        "kept_sites": 0,
        "dup_sites": 0,
        "dropped_local": 0,
        "dropped_empty": 0,
        "csp_sites": 0,
        "maccms_sites": 0,
        "type4_sites": 0,
        "sites_with_jar": 0,
    }

    for sid, _name, data, _url in fetched:
        for raw_site in data.get("sites", []) or []:
            if not isinstance(raw_site, dict):
                continue
            # 浅拷贝并打上来源标记，供「阅映精选版」按订阅轮转；不污染 fetched 原对象。
            site = dict(raw_site)
            site["_src"] = sid
            stats["raw_sites"] += 1
            api = str(site.get("api") or "").strip()
            ext = site.get("ext")

            if not api and not ext:
                stats["dropped_empty"] += 1
                continue
            if api.startswith("http") and _is_local_proxy(api):
                stats["dropped_local"] += 1
                continue

            is_csp = api.lower().startswith("csp_")
            if is_csp:
                stats["csp_sites"] += 1
                if site.get("spider") or site.get("jar"):
                    stats["sites_with_jar"] += 1
                site_key = str(site.get("key") or "").strip()
                fp = ext_fingerprint(ext)
                # 去重键不含 jar：同一站点在不同订阅里可能绑了不同 jar，
                # 但「类名 + key + ext 配置」相同就是同一个站，合并为一条，
                # jar 按 _jarRank（站点自带 > 订阅顶层）择优保留。
                dedup_key = f"csp|{api.lower()}|{site_key}|{fp}"
            else:
                if str(site.get("type") or "") == "4":
                    stats["type4_sites"] += 1
                elif api:
                    stats["maccms_sites"] += 1
                # 几十个 JS 源共用同一个 drpy2 引擎地址，真区别在 ext 的规则文件上：
                # 只按 api 去重会把它们并成一条，等于把整批 JS 源丢掉。
                if _site_js(site):
                    dedup_key = f"js|{normalize_api(api)}|{ext_fingerprint(ext)}"
                else:
                    dedup_key = "api|" + normalize_api(api)

            if dedup_key in best:
                stats["dup_sites"] += 1
                if site_rank(site) > site_rank(best[dedup_key]):
                    best[dedup_key] = site
                continue
            best[dedup_key] = site
            order.append(dedup_key)

    final_sites = []
    for k in order:
        s = best[k]
        s.pop("_jarRank", None)  # 内部择优标记不写进产物
        # 保留 _src（来源 id）供精选轮转使用；写全量产物前由 main 统一清理。
        final_sites.append(s)
    merged["sites"] = final_sites
    stats["kept_sites"] = len(merged["sites"])

    for field in ("lives", "parses", "doh", "rules", "flags", "exts"):
        merged[field] = _merge_list(fetched, field)

    return merged, stats


# --------------------------------------------------------------------------- #
# 阅映精选版：只留影视点播源并按订阅轮转（阅映导入上限已放到 3000）
# --------------------------------------------------------------------------- #
YUEYING_CAP = 3000  # 与阅映 VideoSourceImport.maxEntries 对齐，留下全部可用影视源

# 明确不是「影视点播」的 csp 类名前缀（网盘/音乐/听书/直播/配置/豆瓣等）。
# 这些类即使在某个订阅里被挂了影视名字，也不是阅映 video 模块能播的东西。
NON_VIDEO_CSP_PREFIXES = (
    # 配置中心 / 本地文件 / 推送 / 关于 / 测试
    "csp_config", "csp_aaconfig", "csp_wexconfig", "csp_wexokconfig",
    "csp_panconfig", "csp_localfile", "csp_local", "csp_push", "csp_about",
    "csp_hbxlei8",
    # 豆瓣推荐 / 元数据（阅映有独立元数据链路，不作为播放源）
    "csp_douban", "csp_doudou", "csp_tgdouban",
    # 音乐 / 听书 / 电台 / KTV
    "csp_music", "csp_ting", "csp_book", "csp_kugou", "csp_kuwo", "csp_qtfm",
    "csp_czyy", "csp_tsaowu", "csp_tsty", "csp_tstzg", "csp_tingshu", "csp_hbting",
    # 直播
    "csp_alllive", "csp_liveai", "csp_bilibiliLive", "csp_wexnew", "csp_yj1211",
    # 教学 / 急救 / 养生 / 跳舞
    "csp_firstaid", "csp_yst", "csp_wextangdou", "csp_musicaitangdou",
    # 壁纸
    "csp_wpbzm",
    # 预告片
    "csp_ygp",
    # 网盘 / 云盘 / 盘搜 / 网盘分享（依赖网盘账号，非直接点播）
    "csp_pan", "csp_mogg", "csp_wogg", "csp_wobg", "csp_libvio", "csp_moli",
    "csp_meijumi", "csp_alist", "csp_ali", "csp_quark", "csp_p123", "csp_p189",
    "csp_thunder", "csp_uc", "csp_p115", "csp_hdh", "csp_yunpan", "csp_hunhepan",
    "csp_eighteight", "csp_panyq", "csp_miaosou", "csp_funletu", "csp_quarkpanso",
    "csp_panta", "csp_dapan", "csp_pika", "csp_qianfan", "csp_yunso", "csp_xb6v",
    "csp_duopan", "csp_pinglian", "csp_qwmp4", "csp_zmi", "csp_guanying",
    "csp_fourkzn", "csp_xiaozhang", "csp_huamu", "csp_mydrive", "csp_mypan",
    "csp_tgyunpan", "csp_tianyi", "csp_yingso", "csp_pansou", "csp_pansearch",
    "csp_yiso", "csp_upyun", "csp_baiku", "csp_kule", "csp_mipan", "csp_qupanso",
    "csp_pansougo", "csp_yingso",
    # 搜索聚合壳（本身不播放）
    "csp_guigui",
    # 拼音命名的网盘/4K 资源搜索类（探查中实际出现的类名）
    "csp_4kzhinan", "csp_xunlei", "csp_xunlei8",
)

# 名字命中这些词的 csp 站视为非影视点播（高置信，几乎不会误伤影视源）。
NON_VIDEO_NAME_WORDS = (
    "音乐", "听书", "有声", "电台", "ktv", "直播", "网盘", "云盘", "配置中心",
    "配置┃", "推送", "本地视频", "本地存储", "本地文件", "教学", "教程", "急救",
    "预告", "壁纸", "豆瓣", "关于", "测试", "广告", "跳舞", "养生", "播客", "儿童", "p2p",
)

# 影视相关度打分词：用于同一订阅内部排序，把真正的点播站排到轮转名额前面。
VIDEO_NAME_WORDS = (
    "影视", "电影", "剧集", "动漫", "番剧", "追剧", "影院", "高清", "资源", "在线",
    "播放", "视频", "美剧", "韩剧", "日剧", "国产", "港剧", "综艺", "纪录", "短剧",
    "院线", "蓝光", "4k", "1080", "剧场", "美剧", "日剧", "韩剧", "番", "剧", "影",
)


def _is_resolver_shell(url: str) -> bool:
    """识别「解析/跳转壳」地址：本身不是采集接口，只是把真实接口当参数转发。

    典型：https://jkk.zyzqcb.cc/jkk.php?url= 、https://jx.789jiexi.icu:4433/?url=
    这类地址在同一订阅里被几十个站共用，阅映会按 url 去重导致只剩一个源。
    """
    u = url.lower()
    if "?url=" in u or "&url=" in u:
        return True
    return any(seg in u for seg in ("jkk.php", "jiexi", "/jx?", "parse.php", "player.php"))


_LOOPBACK_RE = re.compile(
    r"(?:https?://)?(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[::1\])(?::\d+)?",
    re.IGNORECASE,
)


def _has_loopback(site: dict) -> bool:
    """站点任意字段（常见于 ext.cookie / ext.json）指向本机回环服务。

    这类配置依赖 TVBox 同机起的本地代理 / cookie 服务（如 127.0.0.1:9978），
    阅映里没有该服务，导入也不可用；全量版保留（TVBox 玩家可能自用），精选版剔除。
    """
    try:
        blob = json.dumps(site, ensure_ascii=False)
    except (TypeError, ValueError):
        blob = str(site)
    return bool(_LOOPBACK_RE.search(blob))


def _site_js(site: dict) -> bool:
    """TVBox 的 JS 源：api 或 ext 里有 .js 地址（阅映走 Node + drpy2 引擎）。"""
    api = str(site.get("api") or "").strip().lower()
    if ".js" in api:
        return True
    ext = site.get("ext")
    return isinstance(ext, str) and ".js" in ext.lower()


def _site_unsupported(site: dict) -> str:
    """阅映解析器根本不会入库的形态，精选版直接排除，避免白占名额。"""
    api = str(site.get("api") or "").strip()
    low = api.lower()
    if str(site.get("type") or "").strip() == "4":
        return "type4"
    if low.startswith("node:") or ".py" in low:
        return "script"
    if ".js" in low or _site_js(site):
        # JS 源要能下载：api 与 ext 至少一个是绝对地址
        ext = site.get("ext")
        ext_text = ext.strip().lower() if isinstance(ext, str) else ""
        if not (low.startswith("http") or ext_text.startswith("http")):
            return "nojs"
        return ""
    if _has_loopback(site):
        return "local"
    if low.startswith("csp_"):
        spider = str(site.get("spider") or site.get("jar") or "").strip()
        if not spider.startswith("http"):
            return "nojar"
        return ""
    if api.startswith("http"):
        return ""
    return "other"


def _is_non_video_csp(site: dict) -> bool:
    api = str(site.get("api") or "").strip().lower()
    name = str(site.get("name") or "")
    if any(api.startswith(p) for p in NON_VIDEO_CSP_PREFIXES):
        return True
    if any(w in name.lower() for w in NON_VIDEO_NAME_WORDS):
        return True
    return False


def _video_relevance(site: dict) -> int:
    name = str(site.get("name") or "").lower()
    score = 0
    for w in VIDEO_NAME_WORDS:
        if w in name:
            score += 1
    # 带搜索/筛选开关的源更可能是完整点播源
    for flag in ("searchable", "quickSearch", "filterable"):
        if site.get(flag) in (1, "1", True):
            score += 2
    return score


# --------------------------------------------------------------------------- #
# 自建源：自己发站、自己写规则的那批（config/self_sites.json）
#
# 跟采集订阅不掺在一起：这里每个站都要跟着「域名换」走，所以每轮都探活一次，
# 请求 home 让 requests 自己跟 301/302 到最终域名，再打一遍搜索接口确认没被
# WAF 拦。探到的最终域名写进精选，App 侧按 adapter 字段建源。
# --------------------------------------------------------------------------- #
SELF_SITES_FILE = os.path.join(ROOT, "config", "self_sites.json")
SELF_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
WAF_MARKS = ("safeline", "雷池", "challenge.js", "Just a moment", "cf-browser-verification")


def _self_abs(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    if u.startswith("//"):
        return "https:" + u
    if not re.match(r"^https?://", u, re.I):
        return "https://" + u
    return u


def _self_probe(home: str, probe: dict):
    """探一个候选地址。返回 (最终域名, 说明)。可用时最终域名非空。"""
    headers = {"User-Agent": SELF_UA}
    try:
        r = requests.get(home, headers=headers, timeout=25, verify=False, allow_redirects=True)
    except Exception as e:
        return "", f"请求失败 {type(e).__name__}"
    final = (r.url or home).rstrip("/")
    if r.status_code >= 400:
        return "", f"HTTP {r.status_code}"
    body = r.text or ""
    if len(body) < 2000:
        return "", f"内容过短 {len(body)}"
    for mark in WAF_MARKS:
        if mark.lower() in body.lower():
            return "", f"命中 WAF 拦截页（{mark}）"

    tpl = (probe.get("search") or "").strip()
    if tpl:
        kw = probe.get("keyword") or "流浪地球"
        try:
            target = tpl.replace("{base}", final).replace("{kw}", urllib.parse.quote(kw))
        except Exception:
            return "", "搜索模板写法有问题"
        try:
            sr = requests.get(target, headers=headers, timeout=25, verify=False)
        except Exception as e:
            return "", f"搜索请求失败 {type(e).__name__}"
        if sr.status_code >= 400:
            return "", f"搜索接口 HTTP {sr.status_code}"
        expect = probe.get("expect") or ""
        if expect and expect not in (sr.text or ""):
            return "", f"搜索没命中「{expect}」"
    return final, "ok"


def probe_self_sites() -> list:
    """把 config/self_sites.json 里的站逐个探活，产出可并入精选的站点条目。"""
    if not os.path.exists(SELF_SITES_FILE):
        return []
    try:
        with open(SELF_SITES_FILE, encoding="utf-8") as f:
            items = json.load(f)
    except Exception as e:
        print(f"[SELF] 清单读不出来：{e}")
        return []
    if isinstance(items, dict):
        items = items.get("sites") or []
    if not isinstance(items, list):
        return []

    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        if not key:
            continue
        probe = item.get("probe") or {}
        cands = [_self_abs(item.get("home"))]
        for m in item.get("mirrors") or []:
            cands.append(_self_abs(m))
        cands = [c for c in cands if c]

        hit = None
        stale = False
        seen = set()
        for home in cands:
            if home in seen:
                continue
            seen.add(home)
            final, note = _self_probe(home, probe)
            if final:
                hit = (home, final)
                break
            print(f"[SELF] {key}  {home} 不可用：{note}")
        if not hit:
            # 云端 IP 常被站点 WAF 拦（GitHub Actions 跑就不通），探不通不能把源丢掉：
            # 沿用上次探到的域名，标 stale 让 App 照样能建源。
            last_good = _self_abs(item.get("lastGood"))
            if last_good:
                print(f"[SELF] {key}  探活全失败，沿用上次域名 {last_good}（stale）")
                hit = (last_good, last_good)
                stale = True
            else:
                print(f"[SELF] {key}  全部候选都不可用，本轮跳过")
                continue

        home_used, final = hit
        if not stale:
            item["lastGood"] = final
        site = {
            "key": key,
            "name": item.get("name") or key,
            "type": 0,                      # 0 = 自定义，App 按 adapter 建
            "api": final,
            "adapter": item.get("adapter") or key,
            "searchable": 1,
            "quickSearch": 1,
            "filterable": 0,
            "ext": item.get("ext") or {},
            "selfBuilt": True,
        }
        if home_used.rstrip("/") != final.rstrip("/"):
            site["fromHome"] = home_used          # 记一笔：这个域名是跟跳转跟出来的
        if stale:
            site["stale"] = True                  # 这轮没探通，域名是上次的
        out.append(site)
        print(f"[SELF] {key}  可用 → {final}"
              + (f"（由 {home_used} 跳转）" if site.get("fromHome") else ""))
    _save_self_last_good(items)
    return out


def _save_self_last_good(items: list) -> None:
    """把本轮探到的域名回写到清单，供下次探不通时兜底。"""
    try:
        with open(SELF_SITES_FILE, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except Exception as e:
        print(f"[SELF] 回写 lastGood 失败：{e}")


def build_yueying_selection(merged: dict, cap: int = YUEYING_CAP):
    """
    从全量合并结果里挑出适配阅映的精选单仓：
    - 排除阅映不支持的形态（js/py/type4/无 jar）与非影视点播类（网盘/音乐/直播等）；
    - maccms 采集站（原生适配器最稳）与网页站优先全收；
    - csp_ 影视源按「订阅来源」round-robin 轮转，保证 12 个订阅都有代表，
      不会被排在前面的几个订阅霸满名额；
    - 总数控制在 cap 以内，阅映一次导入不被截断。
    返回 (精选 dict, 统计 dict)。
    """
    maccms, web, csp_video, js_sites = [], [], [], []
    excluded = {
        "script": 0, "nojs": 0, "type4": 0, "other": 0, "nojar": 0,
        "nonvideo": 0, "local": 0, "dup_api": 0, "dup_csp": 0,
    }

    for s in merged.get("sites", []) or []:
        reason = _site_unsupported(s)
        if reason:
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        api = str(s.get("api") or "").strip()
        if api.lower().startswith("csp_"):
            if _is_non_video_csp(s):
                excluded["nonvideo"] += 1
                continue
            csp_video.append(s)
        elif _site_js(s):
            if _is_non_video_csp(s):
                excluded["nonvideo"] += 1
                continue
            js_sites.append(s)
        elif "/api.php" in api:
            maccms.append(s)
        else:
            web.append(s)

    # 采集站 + 网页站优先（数量小、最稳）。用拷贝，避免 pop 内部字段时改到 merged 原对象。
    # 阅映普通站取的是 entry['url'] ?? entry['api']，而「刺桐」系列采集站把真实接口放在
    # api、把解析器地址放在 url（如 jkk.php?url=），会被阅映误当成同一个解析地址去重。
    # 这里把「url 是解析壳、api 才是采集接口」的条目归一：删掉 url，让阅映走 api。
    chosen = []
    seen_api = set()
    # JS 源排最前：实测规则可下载率远高于 jar（73/113 vs 2/60），优先保它们。
    for s in list(js_sites) + list(maccms) + list(web):
        api_raw = str(s.get("api") or "").strip()
        url_raw = str(s.get("url") or "").strip()
        # url 指向解析/跳转壳（路径含 jkk.php / jiexi / ?url= 等），而 api 是真实采集接口
        if api_raw and url_raw and _is_resolver_shell(url_raw):
            s = dict(s)
            s.pop("url", None)
        api = normalize_api(api_raw)
        # 一堆 JS 源共用同一个 drpy2 引擎地址，真区别在 ext 的规则文件上，
        # 只按 api 去重会把它们全并成一条。
        if _site_js(s):
            ext = s.get("ext")
            ext_text = (
                ext
                if isinstance(ext, str)
                else json.dumps(ext, ensure_ascii=False, sort_keys=True)
            )
            api = f"{api}|{ext_text}"
        if api and api in seen_api:
            excluded["dup_api"] = excluded.get("dup_api", 0) + 1
            continue
        if api:
            seen_api.add(api)
        chosen.append(dict(s))
    covered = {str(s.get("_src") or "") for s in chosen}

    # csp 按来源分组，组内按影视相关度降序。
    # 阅映对 csp 的去重 id = jar + 类名 + 站点 key（key 缺失时用 name|ext），
    # 所以同一订阅内「同 jar + 同类名 + 同 key」的重复条目也会被阅映丢弃，这里先剔掉。
    groups = {}
    for s in csp_video:
        groups.setdefault(str(s.get("_src") or ""), []).append(s)
    for sid in groups:
        groups[sid].sort(key=lambda x: -_video_relevance(x))

    def yueying_csp_dedup_key(site: dict) -> str:
        api = str(site.get("api") or "").strip()
        jar = str(site.get("spider") or site.get("jar") or "").strip().split(";")[0]
        key = str(site.get("key") or "").strip()
        if key:
            sig = key
        else:
            ext = site.get("ext")
            ext_text = ext if isinstance(ext, str) else json.dumps(ext, ensure_ascii=False, sort_keys=True)
            sig = f"{site.get('name','')}|{ext_text}"
        return f"{jar}|{api.lower()}|{sig}"

    # round-robin 跨来源轮转；每轮先跳过会被阅映去重的条目，直到凑满 cap 或候选耗尽。
    sids = sorted(groups.keys())
    idx = {sid: 0 for sid in sids}
    seen_csp = set()
    while len(chosen) < cap:
        progressed = False
        for sid in sids:
            if len(chosen) >= cap:
                break
            while idx[sid] < len(groups[sid]):
                cand = groups[sid][idx[sid]]
                idx[sid] += 1
                dk = yueying_csp_dedup_key(cand)
                if dk in seen_csp:
                    excluded["dup_csp"] = excluded.get("dup_csp", 0) + 1
                    continue
                seen_csp.add(dk)
                picked = dict(cand)
                chosen.append(picked)
                covered.add(sid)
                progressed = True
                break
        if not progressed:
            break

    # 清理拷贝上的内部字段（不影响 merged 原对象）
    for s in chosen:
        s.pop("_src", None)
        s.pop("_jarRank", None)

    selection = dict(merged)
    selection["sites"] = chosen
    selection["warningText"] = (
        f"阅映精选版：从 {len(merged.get('sites') or [])} 个聚合站点中"
        f"筛出 {len(chosen)} 个影视点播源（采集站 {len(maccms)}、网页站 {len(web)}、"
        f"jar 影视源 {len(chosen) - len(maccms) - len(web)}），按订阅轮转，全集导入阅映"
    )
    sel_stats = {
        "selected": len(chosen),
        "maccms": sum(1 for s in chosen if "/api.php" in str(s.get("api") or "")),
        "web": sum(1 for s in chosen if "/api.php" not in str(s.get("api") or "")
                   and not str(s.get("api", "")).lower().startswith("csp_")),
        "csp_video": sum(1 for s in chosen if str(s.get("api", "")).lower().startswith("csp_")),
        "sources_covered": len(covered),
        "sources": sorted(x for x in covered if x),
        "excluded": excluded,
        "csp_pool": len(csp_video),
    }
    return selection, sel_stats


def _merge_list(fetched, field):
    seen = set()
    out = []
    for _sid, _name, data, _url in fetched:
        for item in data.get(field, []) or []:
            if isinstance(item, dict):
                ident = item.get("name") or item.get("url") or json.dumps(
                    item, ensure_ascii=False, sort_keys=True
                )
            else:
                ident = str(item)
            if ident in seen:
                continue
            seen.add(ident)
            out.append(item)
    return out


# --------------------------------------------------------------------------- #
# README / 徽章
# --------------------------------------------------------------------------- #
README_PATH = os.path.join(ROOT, "README.md")
STATUS_START = "<!-- STATUS_START -->"
STATUS_END = "<!-- STATUS_END -->"


def update_readme(status, ok_count, total, merge_stats=None):
    if not os.path.exists(README_PATH):
        return
    with open(README_PATH, "r", encoding="utf-8") as f:
        readme = f.read()
    if STATUS_START not in readme or STATUS_END not in readme:
        return

    lines = []
    lines.append(f"> 🔄 最近更新：{status['updated_at']}（北京时间） · 成功 **{ok_count}/{total}** 个源")
    if merge_stats:
        lines.append(
            f"> 📦 聚合站点 **{merge_stats['kept_sites']}** 个"
            f"（原始 {merge_stats['raw_sites']}，去重 {merge_stats['dup_sites']}，"
            f"csp_ 蜘蛛 {merge_stats['csp_sites']}，采集站 {merge_stats['maccms_sites']}，"
            f"剔除本机代理 {merge_stats['dropped_local']}、空壳 {merge_stats['dropped_empty']}）"
        )
    lines.append("")
    lines.append("| 配置源 | 状态 | 使用地址 |")
    lines.append("| --- | --- | --- |")
    for s in status["sources"]:
        if s.get("cached"):
            lines.append(f"| {s['name']} | 📦 缓存 | 上次成功配置（本次未抓到，沿用缓存） |")
        elif s["ok"]:
            lines.append(f"| {s['name']} | ✅ 成功 | `{s['used_url']}` |")
        else:
            err = (s.get("error") or "").replace("|", "/")
            if len(err) > 60:
                err = err[:57] + "..."
            lines.append(f"| {s['name']} | ❌ 失败 | {err} |")
    block = "\n".join(lines)

    prefix = readme.split(STATUS_START, 1)[0]
    suffix = readme.split(STATUS_END, 1)[1]
    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(f"{prefix}{STATUS_START}\n{block}\n{STATUS_END}{suffix}")


def write_badge(ok_count, total, kept=None):
    if total == 0 or ok_count == 0:
        color = "red"
    elif ok_count < total:
        color = "orange"
    else:
        color = "green"
    message = f"{ok_count}/{total} 源" + (f" · {kept} 站" if kept else "")
    badge = {"schemaVersion": 1, "label": "TVBox 配置", "message": message, "color": color}
    with open(os.path.join(OUTPUT_DIR, "shield.json"), "w", encoding="utf-8") as f:
        json.dump(badge, f, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def main() -> int:
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    tz = datetime.timezone(datetime.timedelta(hours=8))
    now_str = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")

    repo = os.environ.get("GITHUB_REPOSITORY") or os.environ.get("REPO") or DEFAULT_REPO
    raw_base = f"https://cdn.jsdelivr.net/gh/{repo}@main/output"

    status = {"updated_at": now_str, "repo": repo, "sources": []}
    subscriptions = []
    fetched = []

    ok_count = 0
    seen_urls = set()  # config 里重复 URL（如老刘备=liucn_m）只抓一次

    for src in cfg.get("sources", []):
        name = src.get("name", "未知")
        sid = src.get("id", name)
        urls = src.get("urls", [])

        entry = {"id": sid, "name": name, "ok": False, "used_url": None, "error": None}
        saved = False

        for url in urls:
            if url in seen_urls:
                print(f"[SKIP] {name}  URL 与前面的源重复：{url}")
                continue
            try:
                data = fetch_config(url)
                seen_urls.add(url)
                normalized = normalize_subscription(data, url)

                # 单源存档里不写内部择优标记（_jarRank），merge 用的是内存对象，不受影响。
                archive = json.loads(json.dumps(normalized, ensure_ascii=False))
                for _s in archive.get("sites", []) or []:
                    if isinstance(_s, dict):
                        _s.pop("_jarRank", None)
                out_path = os.path.join(OUTPUT_DIR, f"{sid}.json")
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(archive, f, ensure_ascii=False, indent=2)

                entry["ok"] = True
                entry["used_url"] = url
                entry["error"] = None
                subscriptions.append({"name": name, "url": f"{raw_base}/{sid}.json"})
                fetched.append((sid, name, normalized, url))
                ok_count += 1
                saved = True
                print(f"[OK]   {name} <- {url}  (sites={len(normalized.get('sites', []) or [])})")
                break
            except Exception as e:  # noqa: BLE001
                print(f"[FAIL] {name}  {url}  ->  {e}")
                entry["error"] = str(e)

            time.sleep(URL_INTERVAL)

        if not saved:
            cache_path = os.path.join(OUTPUT_DIR, f"{sid}.json")
            if os.path.exists(cache_path):
                try:
                    with open(cache_path, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    if is_valid_tvbox_config(cached):
                        subscriptions.append({"name": name, "url": f"{raw_base}/{sid}.json"})
                        fetched.append((sid, name, cached, ""))
                        entry["ok"] = True
                        entry["cached"] = True
                        entry["used_url"] = "(缓存)"
                        ok_count += 1
                        saved = True
                        print(f"[CACHE] {name}  使用上次缓存配置")
                except Exception:
                    pass
            if not saved:
                entry["error"] = entry["error"] or "所有地址均失败"
                print(f"[FAIL] {name}  全部地址失败")

        status["sources"].append(entry)
        time.sleep(SOURCE_INTERVAL)

    merged, merge_stats = merge_configs(fetched)
    if merged is not None:
        # 先构建阅映精选（依赖 merged 里的 _src 来源标记）。
        selection, sel_stats = build_yueying_selection(merged)

        # 自建源已经从聚合里拆出去，独立维护在 M:\YueYingSources（本地，不上仓库）。
        # 真要让订阅带上，跑之前设 SELF_SITES=1。
        if os.environ.get("SELF_SITES", "0") == "1":
            self_sites = probe_self_sites()
            if self_sites:
                known = {str(s.get("key") or "") for s in selection.get("sites", [])}
                added = [s for s in self_sites if s["key"] not in known]
                if added:
                    selection.setdefault("sites", []).extend(added)
                print(f"自建源：探活 {len(self_sites)} 条，新增 {len(added)} 条")

        yueying_path = os.path.join(OUTPUT_DIR, "yueying.json")
        with open(yueying_path, "w", encoding="utf-8") as f:
            json.dump(selection, f, ensure_ascii=False, indent=2)
        # 中文别名，方便在仓库网页里直接辨认；内容与 yueying.json 完全一致。
        alias_path = os.path.join(OUTPUT_DIR, "阅映聚合.json")
        with open(alias_path, "w", encoding="utf-8") as f:
            json.dump(selection, f, ensure_ascii=False, indent=2)
        print(
            f"阅映精选：{yueying_path}（{sel_stats['selected']} 站 = "
            f"采集 {sel_stats['maccms']} + 网页 {sel_stats['web']} + "
            f"jar 影视 {sel_stats['csp_video']}，覆盖 {sel_stats['sources_covered']} 个订阅；"
            f"排除 {sel_stats['excluded']}）"
        )

        # 全量单仓写盘前清理内部来源标记（深拷贝，不影响内存里的 merged）。
        full = json.loads(json.dumps(merged, ensure_ascii=False))
        for _s in full.get("sites", []) or []:
            _s.pop("_src", None)
            _s.pop("_jarRank", None)
        merged_path = os.path.join(OUTPUT_DIR, "单仓聚合.json")
        with open(merged_path, "w", encoding="utf-8") as f:
            json.dump(full, f, ensure_ascii=False, indent=2)
        print(
            f"聚合单仓：{merged_path}（保留 {merge_stats['kept_sites']} 站 / "
            f"原始 {merge_stats['raw_sites']} / 去重 {merge_stats['dup_sites']}）"
        )

        # 多仓订阅里把精选版放在最前，支持多仓的客户端可直接切到它。
        subscriptions.insert(
            0, {"name": "阅映精选聚合（推荐阅映）", "url": f"{raw_base}/yueying.json"}
        )

    with open(os.path.join(OUTPUT_DIR, "多仓订阅.json"), "w", encoding="utf-8") as f:
        json.dump({"urls": subscriptions}, f, ensure_ascii=False, indent=2)

    status["updated_at"] = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")
    status["merge"] = merge_stats
    with open(os.path.join(OUTPUT_DIR, "status.json"), "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)

    total = len(cfg.get("sources", []))
    write_badge(ok_count, total, merge_stats.get("kept_sites") if merge_stats else None)
    update_readme(status, ok_count, total, merge_stats)

    print("\n" + "=" * 50)
    print(f"本次更新：{ok_count}/{total} 个源成功")
    if ok_count == 0:
        print("没有任何源更新成功，返回非 0 退出码。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
