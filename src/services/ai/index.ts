/**
 * AI 健康分析统一入口：按配置分发 mock / DeepSeek。
 * 被 mock/api.ts 调用；屏幕组件只依赖 api，不直接 import 本目录。
 */
import { HealthInsight } from '../../mock/types';
import { effectiveProvider, getAiConfig } from './config';
import { deepseekInsight } from './deepseek';
import { mockInsight } from './mock';

export type { HealthInsightInput } from './stats';

export async function generateHealthInsight(
  input: import('./stats').HealthInsightInput,
): Promise<HealthInsight> {
  const cfg = getAiConfig();
  if (effectiveProvider(cfg) === 'deepseek') {
    return deepseekInsight(input, cfg);
  }
  return mockInsight(input);
}
