/**
 * DS-Sentinel LLM Bridge
 * WorkBuddy云服务LLM的node桥接：Python实验脚本通过stdin/stdout调用
 * 输入stdin: {"prompt": "...", "model": "deepseek-v4-flash"}
 * 输出stdout: {"content": "..."}
 */
const { createWorkBuddyCloud } = require('@tencent-ai/workbuddy-cloud-sdk')

// publicConfig（匿名模式，publishableKey无权限含义，可入仓）
const ENDPOINT = 'https://ds-sentinel-llm-lab.app.workbuddy.host'
const PUBLISHABLE_KEY = 'wbpk_f7Vo2M4uRRRk0Yqc40OENs_dwUsccMIjxRE0AFm3AcFIgkGIC21XZ1I'

async function main() {
  let input = ''
  process.stdin.setEncoding('utf-8')
  for await (const chunk of process.stdin) input += chunk
  const { prompt, model } = JSON.parse(input)

  const cloud = createWorkBuddyCloud({
    endpoint: ENDPOINT,
    publishableKey: PUBLISHABLE_KEY,
  })

  const stream = await cloud.llm.chat.completions.create({
    model: model || 'deepseek-v4-flash',
    messages: [
      { role: 'system', content: 'You are a hardware engineer extracting parameters from datasheets. Output strict JSON only, no explanations.' },
      { role: 'user', content: prompt },
    ],
    temperature: 0.1,
    stream: true,
  })

  let content = ''
  for await (const chunk of stream) {
    const delta = chunk.choices && chunk.choices[0] && chunk.choices[0].delta
    if (delta && delta.content) content += delta.content
  }
  process.stdout.write(JSON.stringify({ content }))
}

main().catch(e => {
  process.stdout.write(JSON.stringify({ error: String(e.message || e).slice(0, 400) }))
  process.exit(1)
})
