# 免费端点实测 · 2026-12-21

本机与 GitHub 托管 Linux Runner 分别按默认设置和 curl --noproxy 星号选项请求。000 表示没有 HTTP 响应，200 可能包含验证页。云端取自[第二轮执行](https://github.com/436and251/crude-oil-monitor/actions/runs/50821676212)。链接是实际测试地址，包括故意保留的失效候选。

VPN 栏依据采集后 Windows 路由查询。WLAN 表示本机此时路由未走 Cisco 网卡，VPN 表示经 Cisco，无法推断不使用 VPN 是否可用。两种 curl 设置都不能绕开系统 VPN。云端用户只需能读取公开报告。

|端点|本机默认|本机无显式代理|本机路由|云端默认|云端无显式代理|
|---|---|---|---|---|---|
|[www.eia.gov · balance](https://www.eia.gov/petroleum/supply/weekly/table1.csv)|404|404|VPN|404|404|
|[push2.eastmoney.com · bq](https://push2.eastmoney.com/api/qt/stock/get?fltt=2&secid=112.B00Y&fields=f43,f57,f58,f59,f60,f86)|000|000|WLAN|200|000|
|[www.eia.gov · brent](https://www.eia.gov/dnav/pet/hist/rbrted.htm)|200|200|VPN|200|200|
|[www.stats.gov.cn · cn](https://www.stats.gov.cn/sj/zxfb/202612/t20261215_1966079.html)|200|200|WLAN|200|200|
|[push2.eastmoney.com · east](https://push2.eastmoney.com/api/qt/stock/get?secid=142.scm&fields=f43,f57,f58,f86)|200|000|WLAN|200|302|
|[www.eia.gov · eianews](https://www.eia.gov/rss/todayinenergy.xml)|200|200|VPN|200|200|
|[ir.eia.gov · eiaweekly](https://ir.eia.gov/wpsr/wpsr.csv)|403|403|VPN|403|403|
|[fred.stlouisfed.org · fred](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU)|403|403|VPN|403|403|
|[fred.stlouisfed.org · fx](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXCHUS)|200|200|VPN|403|403|
|[www.chinamoney.com.cn · fxcn](https://www.chinamoney.com.cn/ags/ms/cm-u-bk-ccpr/CcprHis?currency=USD/CNY&pageSize=5)|404|404|WLAN|404|404|
|[push2.eastmoney.com · fxq](https://push2.eastmoney.com/api/qt/stock/get?fltt=2&secid=133.USDCNY&fields=f43,f57,f58,f59,f60,f86)|000|000|WLAN|502|000|
|[api.github.com · github](https://api.github.com/repos/actions/runner/actions/runs?event=schedule&per_page=20)|200|200|VPN|200|200|
|[raw.githubusercontent.com · githubraw](https://raw.githubusercontent.com/436and251/crude-oil-monitor/main/reports/preview.md)|200|200|VPN|200|200|
|[news.google.com · google](https://news.google.com/rss/search?q=crude+oil+when:1d&hl=en-US&gl=US&ceid=US:en)|200|200|VPN|200|200|
|[www.iea.org · iea](https://www.iea.org/reports/oil-market-report-december-2026)|200|200|VPN|403|403|
|[www.ine.cn · ine](https://www.ine.cn/market/tradedata/dailydata/)|200|200|WLAN|200|000|
|[www.maritime.dot.gov · marine](https://www.maritime.dot.gov/msci-advisories)|403|403|VPN|403|403|
|[www.ndrc.gov.cn · ndrc](https://www.ndrc.gov.cn/xwdt/xwfb/)|200|200|WLAN|200|200|
|[www.news.cn · news2](https://www.news.cn/fortune/index.htm)|200|200|WLAN|200|200|
|[www.news.cn · newscn](https://www.news.cn/fortune/)|200|200|WLAN|200|200|
|[ofac.treasury.gov · ofac](https://ofac.treasury.gov/recent-actions)|200|200|VPN|200|200|
|[ofac.treasury.gov · ofac2](https://ofac.treasury.gov/recent-actions/rss.xml)|000|000|VPN|000|000|
|[ofac.treasury.gov · ofac3](https://ofac.treasury.gov/recent-actions.xml)|000|000|VPN|000|000|
|[oilprice.com · oilprice](https://oilprice.com/rss/main)|200|200|VPN|200|200|
|[stooq.com · oilstooq](https://stooq.com/q/l/?s=cl.f&i=d)|000|404|VPN|404|404|
|[www.opec.org · opec](https://www.opec.org/press-releases.html)|403|403|VPN|403|403|
|[www.opec.org · opec2](https://www.opec.org/)|403|403|VPN|403|403|
|[pages.github.com · pages](https://pages.github.com/)|200|200|VPN|200|200|
|[www.chinamoney.com.cn · pbc](https://www.chinamoney.com.cn/chinese/bkccpr/)|200|200|WLAN|200|200|
|[www.ndrc.gov.cn · policy](https://www.ndrc.gov.cn/xwdt/xwfb/202612/t20261210_1410525_ext.html)|200|200|WLAN|200|200|
|[www.eia.gov · prices](https://www.eia.gov/petroleum/prices/)|200|200|VPN|200|200|
|[raw.githubusercontent.com · raw](https://raw.githubusercontent.com/actions/runner/main/README.md)|200|200|VPN|200|200|
|[www.ine.cn · sc](https://www.ine.cn/data/tradedata/future/dailydata/20261221dailydatas.dat)|404|404|WLAN|404|000|
|[www.shfe.com.cn · sc2](https://www.shfe.com.cn/data/tradedata/future/dailydata/20261221dailydatas.dat)|404|404|WLAN|404|000|
|[push2.eastmoney.com · scq](https://push2.eastmoney.com/api/qt/stock/get?fltt=2&secid=142.scm&fields=f43,f57,f58,f59,f60,f86)|000|000|WLAN|200|502|
|[hq.sinajs.cn · sina](https://hq.sinajs.cn/list=SC0,hf_CL,hf_OIL)|403|403|WLAN|403|403|
|[www.stats.gov.cn · stats](https://www.stats.gov.cn/sj/zxfb/)|200|200|WLAN|200|200|
|[www.eia.gov · steo](https://www.eia.gov/outlooks/steo/report/global_oil.php)|200|200|VPN|200|200|
|[www.eia.gov · stock](https://www.eia.gov/dnav/pet/hist/wceSTus1w.htm)|404|404|VPN|404|404|
|[www.eia.gov · stock2](https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W)|200|200|VPN|200|200|
|[www.ukmto.org · ukmto](https://www.ukmto.org/indian-ocean/recent-incidents)|403|403|VPN|403|403|
|[www.eia.gov · weekly](https://www.eia.gov/petroleum/supply/weekly/)|200|200|VPN|200|200|
|[ir.eia.gov · wpsr](https://ir.eia.gov/wpsr/psw00.csv)|200|200|VPN|200|200|
|[www.eia.gov · wti](https://www.eia.gov/dnav/pet/hist/rwtcd.htm)|200|200|VPN|200|200|
|[push2.eastmoney.com · wtiq](https://push2.eastmoney.com/api/qt/stock/get?fltt=2&secid=102.CL00Y&fields=f43,f57,f58,f59,f60,f86)|000|000|WLAN|200|502|
|[query1.finance.yahoo.com · ybrent](https://query1.finance.yahoo.com/v8/finance/chart/BZ=F?interval=1d&range=5d)|429|429|VPN|429|429|
|[query1.finance.yahoo.com · ywti](https://query1.finance.yahoo.com/v8/finance/chart/CL=F?interval=1d&range=5d)|429|000|VPN|429|429|
