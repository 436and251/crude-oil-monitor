# 调度与临时下载

Worker 的 scheduled 事件按 wrangler.toml 的 UTC 时间表向 main 分支的 daily.yml 发送北京时间日期和时段。GitHub 工作流只读，公开快照以临时产物保留三天。不要在脚本或仓库保存凭据。

维护者用 Wrangler 登录，在 Worker Secret 中配置仅限目标仓库的 GITHUB_DISPATCH_TOKEN。需要 Actions 读写权限，定期轮换。用 wrangler deploy --config deploy/clock/wrangler.toml 部署。检查三条定时规则和下次实际运行。配置传播可能延迟。修改仓库时必须同步修改 worker.mjs 中的固定 URL、仓库 ID、工作流 ID，以及两套技能客户端的下载地址。

HTTP 入口仅允许 GET /oil/YYYY-MM-DD/HHMM.zip，日期为晨报日，2343 对应前夜。只代理近三天指定仓库 main 分支中成功的 daily.yml 工作流产物。不能通过 HTTP 触发采集。客户端校验 GitHub 清单摘要、包内文件及时间戳。客户端优先使用只读入口，其次尝试 nightly.link。

本地测试运行 node deploy/clock/test.mjs 和 python -m unittest -q。停用时清空 crons 并部署，同时按需要关闭 workers.dev 与撤销令牌。
