from datetime import timedelta, timezone
from urllib.parse import quote

BJ = timezone(timedelta(hours=8))


def endpoints(now):

    day = f"{now.year}_{now.month}_{now.day}"
    global_k = (
        "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_S"
        + day
        + "=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol="
    )
    urls = {
        "br": global_k + "OIL&_=" + day + "&source=web",
        "cl": global_k + "CL&_=" + day + "&source=web",
        "sc": "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_SC0=/InnerFuturesNewService.getDailyKLine?symbol=SC0",
        "cfets": "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-ccpr/CcprHisNew?currency=USD%2FCNY&pageSize=5",
        "ecb": "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",
        "fx": "https://api.frankfurter.dev/v1/latest?base=USD&symbols=CNY",
        "ofindex": "https://ofac.treasury.gov/recent-actions/index.json",
        "usnews": f"https://home.treasury.gov/news-data/press-releases/search/{now.year}.json",
        "wall": "https://api-one-wscn.awtmt.com/apiv1/content/lives?channel=global-channel&client=pc&limit=50",
        "oil": "https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv",
        "wti": "https://raw.githubusercontent.com/datasets/oil-prices/main/data/wti-daily.csv",
        "eia3": "https://www.eia.gov/outlooks/steo/pdf/steo_tables.pdf",
        "jodicsv": f"https://www.jodidata.org/_resources/files/downloads/oil-data/annual-csv/primary/primaryyear{now.year}.csv",
        "hormuz": "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query?where="
        + quote("portid='chokepoint6'")
        + "&outFields=portname,portid,date,n_tanker,n_total&orderByFields=date%20DESC&resultRecordCount=30&returnGeometry=false&f=json",
        "port_csv": "https://hub.arcgis.com/api/download/v1/items/3da2b9ca97684916b75c4013f95d18ab/csv?layers=0",
        "cn_release": "https://qhweb.eastmoney.com/news/202612083949868119.html",
    }

    urls["mandeb"] = urls["hormuz"].replace("chokepoint6", "chokepoint4")
    urls["malacca"] = urls["hormuz"].replace("chokepoint6", "chokepoint5")
    urls["sc_alt"] = urls["sc"].replace("stock2.finance", "stock.finance")
    urls["gcaptain"] = "https://gcaptain.com/feed/"
    urls["maritime"] = "https://maritime-executive.com/articles.rss"
    for file in ("transits.csv", "events.csv", "oil.csv"):
        urls[file] = (
            "https://raw.githubusercontent.com/jasonhjohnson/strait-of-hormuz-data/main/data/"
            + file
        )
    return urls
