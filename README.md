# 原油晨报 · 技术验证

[云端采集预览](reports/preview.md) · [逐项网络结果](SOURCES.md) · [每轮快照](reports/observations/) · [工作流记录](https://github.com/436and251/crude-oil-monitor/actions)

2026-12-21 进行了本机和 GitHub 托管 Linux 环境的实测。公开文件可匿名获取，读者不用 fork，也不用配置密钥。脚本只使用 Python 标准库和 curl。未接入付费模型、付费行情或交易系统。

## 复现

在仓库根目录用 Python 3.11 以上版本执行。Windows 有多个解释器时可以使用 python3.13。

```sh
python monitor.py collect
python monitor.py preview
python monitor.py latest
python -m unittest -v
```

本地采集写入 local，云端采集写入 reports。latest 优先显示仓库中的正式晨报，再尝试本地及云端预览。需要先同步仓库才能看到新的远端报告。独立复制 Skill 暂时不能自动下载后端。若仅阅读，可直接打开[公开 Markdown](https://raw.githubusercontent.com/436and251/crude-oil-monitor/main/reports/preview.md)。

## 验证范围

- [四端发现测试](https://github.com/436and251/crude-oil-monitor/actions/runs/50821676197)使用同一份指令。Codex 通过 app-server 返回已启用的技能，OpenCode 通过 debug skill 列出技能，Claude Code 通过本地模拟 HTTP 接口验证技能已进入请求，DeepSeek Harness 使用官方文件系统提供程序执行 list 和 get 并验证正文。未测试各模型是否会自主调用，也未测试生产授权。
- [采集和自动提交](https://github.com/436and251/crude-oil-monitor/actions/runs/50822470039)由代码推送触发。原始网页不提交，公开数据包含引用、统计值、新闻链接和抓取时间。采集和置信度判断分开，新闻主题由链接关键词生成，仅供核实。
- [第二轮网络探测](https://github.com/436and251/crude-oil-monitor/actions/runs/50821676212)覆盖 47 个端点，含公共文件和失效候选。仅 HTTP 成功不能证明可用。[第三轮](https://github.com/436and251/crude-oil-monitor/actions/runs/50822053409)确认上海原油主连代码与时间戳可读，交易所页面存在验证，其他行情连接不稳。
- 数据源列表包含本轮日期特定地址。正式采集会从国家统计局和发改委目录查找最新匹配文章。EIA、IEA 英文展望只对本期部分固定表达做提取，格式变化会出现数据缺失。美国现货报价滞后，不能作为实时涨跌。中期判断只是条件推演，未做预测回测。
- 目前仅验证 GitHub 托管采集。本机睡眠、自动唤醒和长期部署不在此次实测范围。公开运营前还需逐源确认再分发许可。

## 归档与维护

试验仅采集一晚。北京时间 2026-12-21 22:26 提交定时探针，次日 00:17、02:17、04:17、06:17、07:17 计划采集，08:00、08:17、08:47 计划发布及检查。执行后查看 [核验记录](reports/verification.md) 与 [正式日档](reports/daily/2026-12-22.md)。文件在对应任务执行前不存在。年度日期表达式另有年份保护，后续年份不会定时采集。

按北京时间读取。目标 08:00，从当日零点至 08:00 之前完成的快照中选择最后一份，按 URL 合并前 24 小时可见线索，写入 reports/daily/YYYY-MM-DD.md、同名 JSON 和 latest 两个文件。08:17 再检查一次，保留实际发布时间。没有合格快照时任务失败，避免把后来信息写进晨报。晚间预览可滚动覆盖。每天的正式归档只写一次。

单元测试用模拟时钟回放真实快照，覆盖截止时点、快照选择、新闻去重、缺失信息、补跑和防重复。真实定时记录应在 Actions 中按 schedule 事件核对。GitHub [说明](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)提到高负载时可能推迟或丢弃计划任务，公共仓库长期无活动也会停用计划。不能保证在 08:00 整可读。

维护者可在 Actions → Beijing oil archive → Disable workflow 停用。云端只授予归档任务写仓库权限。网络测试和技能测试使用只读权限。
