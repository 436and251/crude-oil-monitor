# 免费定时调度试验

**普通读者不需要 GitHub 或调度平台账号。** Skill 默认匿名读取公开归档，由读者已经在用的 Agent 解读。网络不可达时可读取同结构的本地 reports。现有 Agent 的订阅和额度另计。不要在公开仓库、读者的 Skill 或下载包中放维护密钥。

## 建议选择

|方案|维护者需要什么|代价与限制|
|---|---|---|
|[GitHub Actions 原生 schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)|现有仓库|不新注册。本次实测目标 08:00、实际写入 11:54。可做补跑，无法承诺准时|
|[Cloudflare Workers Cron](https://developers.cloudflare.com/workers/configuration/cron-triggers/) → GitHub|一位维护者有 Cloudflare 账号和仓库范围的凭据|推荐先试。[免费限制](https://developers.cloudflare.com/workers/platform/limits/)为每次定时触发 10 ms CPU，只发送请求。正式采集继续在 GitHub 做|
|[cron-job.org](https://cron-job.org/en/faq/) → GitHub|一位维护者注册，平台托管请求头|免费，支持 POST。直接调用需要保存凭据，且本例要求动态北京时间参数，不能拿静态请求体直接替代 Worker|
|[Google Cloud Scheduler](https://cloud.google.com/scheduler/pricing)|维护者有 Google Cloud 结算账号|每个结算账号 3 个免费任务，执行和存储另计|
|[AWS EventBridge Scheduler](https://aws.amazon.com/eventbridge/pricing/)|维护者有 AWS 账号|每月 1400 万次免费调度，通常另配 Lambda，计算、存储等单独核算|

若维护者也不想注册，用现有常开电脑或 NAS 的本地计划任务运行采集和归档，再用现有 GitHub 发布。设备睡眠会失约。无论哪个方案，先在 07:43 生成草稿，08:00 只做归档，08:17 核验。提前生成不能保证整点可见。短期建议单独记录计划时点、请求时点、Runner 开始时间和匿名读者可见时间。

## 维护者操作

仓库的 `.github/workflows/daily.yml` 只接收 workflow_dispatch。旧 night.yml 是一次性测试。Worker 无公开 HTTP 入口。部署前核对 worker.mjs 中的仓库和 main 分支。

1. 在 GitHub 创建短期细粒度令牌，只选此仓库，授予 [Actions 写权限](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)。归档使用工作流自己的 GITHUB_TOKEN。
2. 在 Worker 设置中选择 **Secret** 保存 GITHUB_DISPATCH_TOKEN，或在此目录交互运行 `wrangler secret put GITHUB_DISPATCH_TOKEN`。用 `wrangler secret list` 确认类型为 secret_text。若曾误存为普通变量，应更换并撤销旧令牌。到期前再次轮换。
3. 联调时复制 wrangler.toml 到同目录的临时配置，将 crons 改为对应 UTC 分钟的单次测试计划，在独立 [vars] 表设 SMOKE_AT 为准确的 UTC 时间字符串（含秒和 Z）。用 `wrangler deploy --config 文件名` 部署。仅指定分钟允许触发 test，检查 GitHub 的 smoke 成功且 update 跳过。Cron 配置传播可能需 15 分钟。
4. 正常运行用 `wrangler deploy --config wrangler.toml`，不保留 SMOKE_AT。核对三个 UTC 计划、密钥类型以及下一个实际运行。停用时将 crons 改成空数组并执行 `wrangler triggers deploy`，不再使用时撤销令牌。
5. Worker 超过 10 分钟跳过，Runner 超过 15 分钟拒绝执行。08:17 核验或补跑。两轮都错过或缺少夜间快照时应报告数据缺失，不能将旧日报当作今日报告。

本地测试在仓库根目录运行 `node deploy/clock/test.mjs` 和 `python -m unittest -q`。
