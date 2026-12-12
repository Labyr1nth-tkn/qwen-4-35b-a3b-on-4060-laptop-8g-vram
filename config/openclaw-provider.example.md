# 接入 OpenClaw（示例）

OpenClaw 用 `openai-completions` 协议即可对接 Strata 的 OpenAI 兼容端点。关键是让 provider 指向
`http://127.0.0.1:8080/v1`，并给模型条目设一个合理的 `contextWindow`。

## provider 片段

编辑 `~/.openclaw/openclaw.json` 的 `models.providers`，加入：

```json
"strata": {
  "baseUrl": "http://127.0.0.1:8080/v1",
  "apiKey": "no-key-needed",
  "api": "openai-completions",
  "models": [
    {
      "id": "qwen4-35b-a3b-ud-iq4_xs",
      "name": "Qwen4-35B-A3B (IQ4_XS, 本地)",
      "api": "openai-completions",
      "contextWindow": 32768,
      "maxTokens": 4096,
      "reasoning": true
    }
  ]
}
```

说明：

- **apiKey 随便填**：Strata 引擎默认不校验（没配 `api_key` 时任何 Bearer 都通过）。若你在引擎侧设置了
  `api_key`，这里必须填同一个值。
- `contextWindow` 建议先用 32768。模型支持 131072，但 OpenClaw 的上下文管理会按这个值截断历史；
  聊天场景 32K 足够，且首字明显更快。
- `maxTokens` 是回复长度上限。别设太小（比如 512），否则长回答会被截断；引擎侧还有自己的预算。
- `reasoning: true` 表示模型会输出思考内容；OpenClaw 是否隐藏思考由它自己的界面设置决定。

## 常用验证

```bash
curl http://127.0.0.1:8080/v1/models
curl http://127.0.0.1:8080/health
```

然后用 OpenClaw 发一条短消息确认。若返回空内容或超时：

1. 先看 `curl /v1/models` 是否真的返回模型列表；
2. 再看引擎日志里的 `ready` 与 `MTP` 行；
3. 最后检查客户端是否把 `max_tokens` 设得过小、`stream` 是否被网关破坏。
