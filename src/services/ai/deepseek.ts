/**
 * DeepSeek（OpenAI 兼容）真实调用。抛错交给调用方展示错误态。
 */
import { HealthInsight, HealthSignal, InsightLevel } from '../../mock/types';
import { AiProviderConfig } from './config';
import { buildMessages } from './prompt';
import { HealthInsightInput } from './stats';

const LEVELS: InsightLevel[] = ['ok', 'warn', 'danger'];

function clampScore(v: unknown): number {
  const n = typeof v === 'number' ? v : parseFloat(String(v));
  if (isNaN(n)) return 7;
  return Math.max(0, Math.min(10, Math.round(n * 10) / 10));
}

function normalizeSignals(v: unknown): HealthSignal[] {
  if (!Array.isArray(v)) return [];
  return v.slice(0, 3).map((s, i) => {
    const o = (s ?? {}) as Record<string, unknown>;
    const level = LEVELS.includes(o.level as InsightLevel) ? (o.level as InsightLevel) : 'ok';
    return {
      id: typeof o.id === 'string' && o.id ? o.id : `signal-${i}`,
      level,
      text: typeof o.text === 'string' ? o.text : String(o.text ?? ''),
    };
  });
}

/** 模型偶尔会包 ```json 围栏，剥掉再解析。 */
function parseJsonContent(content: string): unknown {
  const stripped = content.replace(/^\s*```(?:json)?\s*/i, '').replace(/\s*```\s*$/, '');
  return JSON.parse(stripped);
}

export async function deepseekInsight(
  input: HealthInsightInput,
  cfg: AiProviderConfig,
): Promise<HealthInsight> {
  const res = await fetch(`${cfg.baseUrl.replace(/\/$/, '')}/chat/completions`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${cfg.apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      model: cfg.model,
      messages: buildMessages(input),
      temperature: 0.4,
      max_tokens: 2000, // 推理模型（如 MiMo）需给推理留空间
      response_format: { type: 'json_object' },
    }),
    signal: AbortSignal.timeout(cfg.timeoutMs),
  });

  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`DeepSeek 请求失败 ${res.status}: ${body.slice(0, 200)}`);
  }

  const json = (await res.json()) as { choices?: { message?: { content?: string } }[] };
  const content = json.choices?.[0]?.message?.content;
  if (!content) throw new Error('DeepSeek 返回内容为空');

  const parsed = parseJsonContent(content) as Record<string, unknown>;
  const priority = parsed.priority === 'P0' ? 'P0' : 'P1';
  return {
    summary: typeof parsed.summary === 'string' ? parsed.summary : '分析完成',
    score: clampScore(parsed.score),
    priority,
    signals: normalizeSignals(parsed.signals),
    generatedAt: new Date().toISOString(),
    source: 'deepseek',
  };
}
