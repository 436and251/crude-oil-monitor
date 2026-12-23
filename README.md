# 原油晨报 Skill

将 .agents/skills/crude-oil-monitor 复制到 Codex、OpenCode 或 DeepSeek Harness 的项目 .agents/skills 目录。Claude Code 使用 .claude/skills 中的同名目录。使用 Python 3.11+。让 Agent “生成今天的原油晨报并保存在本地”。

## 数据和报告

- 仓库只维护技能、采集代码及测试。云端只读工作流把公开行情作为 Actions 临时文件保留 3 天，无需读者注册。临时文件面向公众，请勿加入私有内容。
- Cloudflare 按北京时间 23:43、00:17、02:17、04:17、06:17、07:17、07:43 触发，08:00 与 08:17 汇总证据。关机不影响采集。首次和补跑可能有延迟。
- 脚本向 GitHub 查询公开清单，经 nightly.link 获取临时文件并校验 GitHub 的 SHA-256 摘要。无可用网络或过期时标记缺失。登录后或按需同步，连续离线超过保留期可能丢失。
- 项目内本地根目录为 local，单独安装默认为 ~/.crude-oil-monitor。cache 保存分时证据，daily 保存当日数据，agent 保存 Agent 正文，audit 保存检查记录。生成需要本机 Agent 可用，模型使用遵循宿主账号设置。

```sh
python .agents/skills/crude-oil-monitor/scripts/sync_oil.py --root local
python .agents/skills/crude-oil-monitor/scripts/brief.py --date YYYY-MM-DD
```

对外部新闻仅作待核线索。不同合约不拼接涨跌幅，过期及缺失值不补零。IEA 和 EIA 分开呈现。历史测试的公开归档已从当前分支移出，旧提交仍可访问。
