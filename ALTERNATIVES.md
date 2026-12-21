# 原油数据替代来源实测

2026-12-21 北京时间晚间。对照 [原始探测](SOURCES.md)。[复测脚本](check_alternatives.py) 和 [Actions 日志](https://github.com/436and251/crude-oil-monitor/actions/runs/50827564145) 独立于正式晨报和定时任务。脚本用 Python、curl 和 pypdf 7.4.2，执行 `python check_alternatives.py`。工作流成功仅表示检查执行完毕，各来源须看日志的日期或报错。日志不发布行情数值和新闻全文。

## 选择依据

17 项中本机 16 项可解析，第二轮云端 15 项可解析。两地 IMF 接口均限流。中国货币网云端[第一轮](https://github.com/436and251/crude-oil-monitor/actions/runs/50827373564)返回 12 月 21 日记录，第二轮 403，暂不作为唯一汇率源。其余项目的通过仅表示该次能提取目标字段。

|用途|可用来源与 GitHub 线索|本机取到的最新内容|使用限制|
|---|---|---|---|
|布伦特、WTI、上海原油|[AKShare 外盘实现](https://github.com/akfamily/akshare/blob/main/akshare/futures/futures_foreign.py) 与 [合约标识](https://github.com/akfamily/akshare/blob/main/docs/data/futures/futures.md)，新浪期货日线 OIL、CL、SC0|12 月 21 日日线|当天记录可能未收盘，连续合约可能换月，不能代替 EIA 现货或取作结算价|
|人民币中间价|[中国货币网](https://www.chinamoney.com.cn/chinese/bkccpr/) CcprHisNew|12 月 21 日，已校验 USD/CNY|中间价和即时汇率分列|
|交叉汇率|[ECB](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml)、[Frankfurter](https://api.frankfurter.dev/v1/latest?base=USD&symbols=CNY)|12 月 18 日|欧洲参考价，可能同源，不算两份独立确认|
|制裁|[OFAC 公告索引](https://ofac.treasury.gov/recent-actions/index.json)、[美国财政部年度索引](https://home.treasury.gov/news-data/press-releases/search/2026.json)|12 月 18 日|需查正文、适用对象、生效日期和豁免，不把名单变动直接解释为出口减少|
|中文快讯|[china-finance-rss](https://github.com/yuxuan-made/china-finance-rss) 的华尔街见闻线索|12 月 21 日，50 条综合快讯|按发布时间去重，只把相关报道作为线索|
|原油产量|[EIA STEO 表 3d](https://www.eia.gov/outlooks/steo/pdf/steo_tables.pdf)|提取到 OPEC+ 总计行 15 个数字字段|表中混有历史、估计、预测。需识别季度、机构口径和表格底色后使用，不等同于 OPEC+ 政策公告|
|进口、产量|[JODI 年度 CSV](https://www.jodidata.org/oil/database/data-downloads.aspx)|中国原油进口、沙特原油产量均到 10 月|注意质量码，KTONS 与 KBD 不同，缺失标志不当零库存|
|海峡通行|[IMF 接口线索](https://github.com/NegativeBounce/api-library/blob/main/apis/port-congestion/imf-portwatch.md)、[海峡镜像](https://github.com/jasonhjohnson/strait-of-hormuz-data)|官方接口 HTTP 200 内含 429。镜像 transits.csv 到 12 月 13 日|注明 IMF PortWatch，船只数不是原油桶数。8 天前的观察不能说明今天是否封航|
|海峡事件和外盘报价|[海峡镜像数据目录](https://github.com/jasonhjohnson/strait-of-hormuz-data/tree/main/data)|events.csv、oil.csv 均到 12 月 21 日|第三方汇总，事件回查来源，价格比对合约代码与 UTC 时间。部分出处为新闻聚合链接|
|现货历史|[datasets/oil-prices](https://github.com/datasets/oil-prices)|12 月 15 日|EIA 镜像，仅用于历史回补|

本机 Windows IPv4 路由抽查中，新浪日线、中国货币网、华尔街见闻走 WLAN。GitHub Raw、EIA、JODI、OFAC、ECB、Frankfurter、ArcGIS 走 Cisco VPN，未验证后者在大陆无 VPN 的连通性。GitHub 托管运行器的成功不等于本机可以直连。免费读取不代表允许公开再分发。

## 工具和集合

- [AKShare](https://github.com/akfamily/akshare) 和 [akshare-skills](https://github.com/acdzh/akshare-skills) 适合查品种和函数。此次只参考公开实现，未安装这些 Skill。
- [RSSHub](https://github.com/DIYgod/RSSHub) 适合将多站点新闻统一为订阅流。先验证真实条目时间和来源，再考虑自建。
- [Playwright](https://github.com/microsoft/playwright) 与 [Crawl4AI](https://github.com/unclecode/crawl4ai) 适合允许访问的动态网页。[Firecrawl Skills](https://github.com/firecrawl/skills) 可供按需查阅，云服务的密钥及额度需另评估。
- [爬虫技能索引](https://github.com/The-Web-Scraping-Insider/awesome-web-scraping-skills)、[金融数据接口索引](https://github.com/jeff3388/awesome-financial-data-apis)、[能源数据源清单](https://github.com/narendranag/global-energy-map/blob/main/docs/data-sources.md) 适合发现候选，不能保证链接仍有效。

保留现有晨报，接入前应连续测试多个交易日、周末和换月日。若出现 429，遵守 Retry-After 并使用带时间戳的历史缓存。验证页、断流或过期时明确写“数据缺失”。
