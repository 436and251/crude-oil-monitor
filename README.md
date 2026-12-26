# 原油晨报 Skill

将 .agents/skills/crude-oil-monitor 复制到 Codex、OpenCode 或 DeepSeek Harness 的项目 .agents/skills 目录。Claude Code 使用 .claude/skills 中的同名目录。使用 Python 3.11+。让 Agent “生成今天的原油晨报并保存在本地”。

## 数据和报告

- 仓库只维护技能、采集代码及测试。云端只读工作流把公开行情作为 Actions 临时文件保留 3 天，无需读者注册。临时文件面向公众，请勿加入私有内容。
- Cloudflare 按北京时间 23:43、00:17、02:17、04:17、06:17、07:17、07:43 触发，08:00 与 08:17 汇总证据。关机不影响采集。首次和补跑可能有延迟。
- 脚本向 GitHub 查询公开清单，优先使用 Cloudflare 只读入口，失败时经 nightly.link 获取临时文件并校验 GitHub 的 SHA-256 摘要。无可用网络或过期时标记缺失。登录后或按需同步，连续离线超过保留期可能丢失。
- 项目内本地根目录为 local，单独安装默认为 ~/.crude-oil-monitor。cache 保存分时证据，daily 保存当日数据，agent 保存 Agent 正文，audit 保存检查记录。生成需要本机 Agent 可用，模型使用遵循宿主账号设置。

```sh
python .agents/skills/crude-oil-monitor/scripts/sync_oil.py --root local
python .agents/skills/crude-oil-monitor/scripts/brief.py --date YYYY-MM-DD
```

对外部新闻仅作待核线索。不同合约不拼接涨跌幅，过期及缺失值不补零。IEA 和 EIA 分开呈现。历史测试的公开归档已从当前分支移出，旧提交仍可访问。

## 如何读中期趋势

- 连续期货比较 5、20 和 60 个日线间隔，剔除最新一根，逐项给出起止日。换月可能影响比较。
- [美国 EIA 周报](https://www.eia.gov/petroleum/supply/weekly/)提供全美及库欣库存、产量、进出口、汽油供应量等。按连续自然周计算 4 周、13 周净变化与上升周数，并用相邻两段四周均值判断方向。缺周不跨越缺口。[汽油供应量是消费的近似指标](https://www.eia.gov/petroleum/supply/weekly/pdf/wpsr-methodology.pdf)。
- [EIA 表 3a](https://www.eia.gov/outlooks/steo/pdf/steo_tables.pdf)比较本季与下季全球产量、消费及供需差，另列中国消费。它是预测。JODI 将连续六个月分为两组，按月份天数比较日均进口、炼厂投入和沙特产量。
- 历史日档只按当时可见的数据分析。现有文件不会因新增指标而自动补写。

## 可选的 Windows 自动补报

本地调度可调用 .agents/skills/crude-oil-monitor/scripts/catchup.py。08:22 后检查近三天数据，08:30 后仅对缺报日期启动独立的 Codex CLI，需要本机已登录 Codex，会消耗宿主额度。一个日期最多尝试一次模型调用。登录或唤醒补跑需配置系统任务，复制技能不会自动注册。检查 local/automation/events.jsonl，创建 local/automation/paused 可暂停自动补报。其他宿主使用 brief.py 和 SKILL.md 手动分析。
