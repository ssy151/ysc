# 影视仓配置聚合仓库（TVBox Config Aggregator）

![配置状态](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Foiybu%2Ftvbox-ysc-config%2Fmain%2Foutput%2Fshield.json)
![更新频率](https://img.shields.io/badge/%E6%9B%B4%E6%96%B0-%E6%AF%8F%E5%A4%A9%202%20%E6%AC%A1-blue)

聚合 **22 个**公开影视仓 / TVBox 订阅：旧 10 源（肥猫、饭太硬、王二小、老刘备、小马、讴歌、4K小盒子、小盒子单仓、拾光多仓、挺好分享多仓）+ 新增 12 源（极恶论坛、fty、小撒、嗷呜、牛儿、liucn 聚合、CT影视、小湖伴、极恶论坛CNS、clun、CNB-jsm、王小二）。通过 **GitHub Actions 每天定时自动更新**，把结果直接提交回本仓库，供 **阅映、影视仓、TVBox、OK影视** 等软件拉取最新接口。

> 针对**阅映 App** 单独产出了 `output/yueying.json` 精选版（≤400 站、按订阅轮转、每个 csp_ 源绑定所属 jar），阅映里直接填这个地址即可；通用 TVBox 客户端用全量 `output/单仓聚合.json`。

> 所有配置均来自互联网公开分享，版权归原作者所有；本仓库仅做聚合与镜像，仅供学习交流，请勿商用。

---

## 一、源可用性状态

<!-- STATUS_START -->
> 🔄 最近更新：2026-12-17 10:44:30（北京时间） · 成功 **20/21** 个源
> 📦 聚合站点 **1255** 个（原始 1606，去重 333，csp_ 蜘蛛 1294，采集站 291，剔除本机代理 10、空壳 8）

| 配置源 | 状态 | 使用地址 |
| --- | --- | --- |
| 肥猫 | ✅ 成功 | `http://肥猫.net/tv` |
| 饭太硬 | ❌ 失败 | HTTPConnectionPool(host='www.xn--sss604efuw.xyz', port=80... |
| 王二小 | ✅ 成功 | `https://d.kstore.dev/download/9280/wex.json` |
| 老刘备 | ✅ 成功 | `https://raw.liucn.cc/box/m.json` |
| 小马 | ✅ 成功 | `https://szyyds.cn/tv/x.json` |
| 讴歌 | 📦 缓存 | 上次成功配置（本次未抓到，沿用缓存） |
| 4K小盒子 | ✅ 成功 | `http://xhztv.top/4k.json` |
| 小盒子单仓 | ✅ 成功 | `http://xhztv.top/xhz` |
| 拾光多仓 | ✅ 成功 | `http://xmbjm.fh4u.org/dc.txt` |
| 挺好分享多仓 | ✅ 成功 | `http://ztha.top/TVBox/GYCK.json` |
| 极恶论坛 | ✅ 成功 | `https://jijietvbox.lol/jieTVbox/jieluntan.json` |
| fty | ✅ 成功 | `https://jijietvbox.lol/tv/fty.json` |
| 小撒 | ✅ 成功 | `https://qist.wyfc.qzz.io/xiaosa/api.json` |
| 嗷呜 | ✅ 成功 | `https://jijietvbox.lol/tv/aowu.json` |
| 牛儿 | ✅ 成功 | `https://jijietvbox.lol/tv/niuer.json` |
| CT影视 | ✅ 成功 | `https://www.cttv.vip/ys/json/ctys.json` |
| 小湖伴 | ✅ 成功 | `https://jijietvbox.lol/tv/xiaohuban.json` |
| 极恶论坛CNS | ✅ 成功 | `https://jijietvbox.lol/jieluntan-cns.json` |
| clun | ✅ 成功 | `https://clun.top/box.json` |
| CNB-jsm | ✅ 成功 | `https://cnb.cool/fish2035/pg/-/git/raw/main/jsm.json` |
| 王小二 | ✅ 成功 | `https://jijietvbox.lol/tv/wangxiaoer.json` |
<!-- STATUS_END -->

## 二、仓库结构

```
tvbox-ysc-config/
├── .github/workflows/update.yml   # GitHub Actions 自动更新工作流
├── config/sources.json            # 配置源列表（主地址 + 备用地址），可自行增删改
├── scripts/update.py              # 核心更新脚本（下载→校验→合并→落盘→更新状态）
├── output/                        # 更新产物（由脚本自动生成并提交）
│   ├── 多仓订阅.json               # 多仓聚合订阅（推荐，App 内可切换各源）
│   ├── 单仓聚合.json               # 单仓聚合（所有源 sites 合并成一个，开箱即用）
│   ├── shield.json                # shields.io 状态徽章数据
│   ├── status.json                # 各源更新状态（机器可读）
│   ├── feimao.json / fantaiying.json / ...  # 各源独立配置
│   └── ...
├── requirements.txt
└── README.md
```

## 三、在阅映 / 影视仓 / TVBox 中使用

### 3.1 阅映 App（推荐填这个）

阅映单订阅一次最多导入 **400** 个源，且只支持 `maccms / maccmsweb / tvbox_jar` 三类适配器，所以用专门的**精选版**：

- **主地址（jsDelivr CDN，国内较稳）**：
  `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/yueying.json`
- 备用地址（GitHub 原始文件，内容最新，国内可能慢）：
  `https://raw.githubusercontent.com/oiybu/tvbox-ysc-config/main/output/yueying.json`
- 备用地址（gh-proxy 加速）：
  `https://gh-proxy.org/https://raw.githubusercontent.com/oiybu/tvbox-ysc-config/main/output/yueying.json`

精选版做了这些适配，**不需要改阅映一行代码**：

1. 总数控制在 380 以内，留 20 个余量，不会被 400 上限截断；
2. 只保留阅映能播的影视点播源，剔除网盘 / 音乐 / 直播 / 电台 / 配置 / 豆瓣等非视频源，以及阅映不支持的 js/py/node 脚本源、无 jar 的 csp 源；
3. 每个 `csp_` 源都注入了**它所属订阅的 jar 绝对地址**（不同订阅的 jar 不一样，旧版共用一个顶层 jar 会导致大量源失效），相对路径的 jar / ext 也已补成绝对 URL；
4. 采集站（maccms）优先，并按订阅来源**轮转**挑选，避免名额被某一个订阅占满；
5. 修正了「刺桐」系列采集站把真实接口放在 `api`、却把解析壳地址放在 `url` 导致阅映按 `url` 去重误删的问题（精选时自动去掉壳 `url`）。

> 阅映里操作：**源管理 → 订阅 → 新增订阅**，粘贴上面的主地址，保存后点一次「刷新」即可。订阅会随 Actions 每天自动更新；若 jsDelivr 缓存了旧文件，可在订阅里手动刷新，或改用 raw 地址。

### 3.2 通用 TVBox / 影视仓（用全量版）

| 类型 | 地址 | 说明 |
| --- | --- | --- |
| **全量单仓聚合** | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/单仓聚合.json` | 所有成功源合并去重，约 1000+ 站，TVBox 直接填 |
| 全量单仓（raw 备用） | `https://raw.githubusercontent.com/oiybu/tvbox-ysc-config/main/output/单仓聚合.json` | 同上，GitHub 原始地址 |
| **多仓订阅** | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/多仓订阅.json` | App 内可在各子订阅之间切换，精选版排在最前 |

> ⚠️ **阅映不要直接填全量版**：全量版有 1000+ 站，会被阅映 400 上限截断（且排在前面的旧源会占满名额）。阅映请用 3.1 的 `yueying.json`。若以后把阅映上限调高，再考虑全量版。

### 3.3 单独使用某个源

| 单仓 | 地址（jsDelivr） |
| --- | --- |
| 肥猫 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/feimao.json` |
| 饭太硬 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/fantaiying.json` |
| 王二小 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/wangerxiao.json` |
| 老刘备 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/laoliubei.json` |
| 小马 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/xiaoma.json` |
| 讴歌 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/ouge.json` |
| 4K小盒子 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/4k.json` |
| 小盒子单仓 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/xiaohezi.json` |
| 拾光多仓 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/shiguang.json` |
| 挺好分享多仓 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/tinghao.json` |
| 极恶论坛 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/jieluntan.json` |
| fty | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/fty.json` |
| 小撒 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/xiaosa.json` |
| 嗷呜 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/aowu.json` |
| 牛儿 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/niuer.json` |
| CT影视 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/ctys.json` |
| 小湖伴 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/xiaohuban.json` |
| 极恶论坛CNS | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/jieluntan_cns.json` |
| clun | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/clun.json` |
| CNB-jsm | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/cnb_jsm.json` |
| 王小二 | `https://cdn.jsdelivr.net/gh/oiybu/tvbox-ysc-config@main/output/wangxiaoer.json` |

> 多仓订阅与单仓文件里的地址由脚本根据 `GITHUB_REPOSITORY` 环境变量自动生成（默认 jsDelivr 前缀）。若 jsDelivr 缓存旧内容，可改用 raw.githubusercontent.com 或 `gh-proxy.org` 加速前缀。

## 四、自动更新机制

- 推送后，GitHub 自动识别 `.github/workflows/update.yml`。
- 默认每天 **02:00 和 14:00（UTC，即北京时间 10:00 和 22:00）** 自动更新一次。
- 也可在 **Actions → Auto Update TVBox Configs → Run workflow** 手动触发。
- 更新结果自动提交回 `main` 分支，README 状态表与徽章同步刷新。
- 工作流使用内置 `GITHUB_TOKEN`，无需配置任何密钥。

## 五、自定义配置源

编辑 `config/sources.json` 即可增删配置源或更换地址：

```json
{
  "id": "mysource",
  "name": "我的源",
  "urls": [
    "https://example.com/tv",
    "https://backup.example.com/tv"
  ]
}
```

- `id`：输出文件名（建议英文小写）。
- `name`：在多仓订阅与状态表中展示的名字。
- `urls`：依次尝试的地址列表，第一个成功的会被使用；可按"主地址在前、备用在后"排列。
- 修改后推送到 `main` 分支即会自动触发一次更新。

## 六、本地手动更新（可选）

```bash
pip install -r requirements.txt
REPO=oiybu/tvbox-ysc-config python scripts/update.py
```

## 七、脚本特性

- **中文域名自动转 punycode**：`饭太硬.com` → `xn--sss604efuw.com`，避免 DNS 解析失败。
- **多地址回退**：每个源按顺序尝试主/备用地址，单个地址失败不影响其他源。
- **智能重试**：仅对超时、连接错误、空响应等瞬态问题退避重试；4xx/5xx 等确定性失败直接跳过。
- **兼容多仓订阅**：既支持单仓（含 sites 字段），也支持多仓订阅（顶层 urls 数组）格式。
- **反爬兼容**：使用简洁 UA（部分接口对完整浏览器 UA 下发挑战页），自动剔除 JSON 内嵌的 `//` 注释，兼容未转义控制字符。
- **聚合单仓**：把所有成功源的 `sites` 按「普通站 api 归一化 / csp 站 类名+key+ext 指纹+jar」去重合并（同名 `csp_XBPQ` 但 ext 选择器不同的站不会被误删），`lives/parses` 等列表合并去重；自动剔除 `127.0.0.1` 等本机代理地址与空壳站。
- **多 jar 绑定**：每个 csp_ 站优先用站点自带 `spider/jar/plugin`，否则注入其所属订阅的顶层 spider 绝对地址，避免多订阅共用一个 jar 导致源失效；相对路径的 jar、ext 自动补全为绝对 URL（保留 `;md5;` 校验段）。
- **阅映精选版**：`output/yueying.json` 专门适配阅映 400 条导入上限与三类适配器，剔除不支持的脚本/网盘/音乐/直播等源，采集站优先、csp 源按订阅轮转，并修正解析壳 `url` 导致的误去重。
- **状态可视化**：每次更新自动刷新 README 状态表与 shields.io 徽章。
- **部分成功可用**：只要有一个源成功就产出可用订阅，失败源自动沿用上次缓存，记录在 `status.json` 与 README 状态表。

## 八、常见问题

- **某个源一直失败？** 大部分源做了地区/频率限制，GitHub Actions 与本地网络环境不同，可能某个环境能访问、另一个不能。脚本会按 `urls` 顺序自动尝试所有备用地址，只把成功的写入。
- **自动提交会不会死循环？** 不会。push 触发只监听 `config/`、`scripts/`、`requirements.txt` 的变更，自动提交只改 `output/` 与 README 状态区，不会再次触发。

## 九、免责声明

本项目仅用于学习、测试与个人使用；聚合的接口资源来自互联网公开分享，版权归原作者所有。若涉及侵权，请联系删除相应内容。
