/**
 * AI 分析配置。Expo 会把 EXPO_PUBLIC_* 静态内联进客户端 bundle（明文），
 * 因此正式部署应走后端代理，不要把生产 key 放进前端环境变量。
 * 注意：必须用点号写法访问 process.env，Expo 的内联不支持中括号。
 */

export type AiProvider = 'mock' | 'deepseek';

export interface AiProviderConfig {
  provider: AiProvider;
  baseUrl: string;
  apiKey: string;
  model: string;
  timeoutMs: number;
}

export function getAiConfig(): AiProviderConfig {
  const provider = process.env.EXPO_PUBLIC_AI_PROVIDER === 'deepseek' ? 'deepseek' : 'mock';
  return {
    provider,
    baseUrl: process.env.EXPO_PUBLIC_DEEPSEEK_BASE_URL || 'https://api.deepseek.com',
    apiKey: process.env.EXPO_PUBLIC_DEEPSEEK_API_KEY || '',
    model: process.env.EXPO_PUBLIC_DEEPSEEK_MODEL || 'deepseek-chat',
    timeoutMs: 20000,
  };
}

/** 实际生效的 provider：要求 deepseek 但没配 key 时静默回退 mock，卡片永远有内容。 */
export function effectiveProvider(cfg: AiProviderConfig): AiProvider {
  if (cfg.provider === 'deepseek' && !cfg.apiKey) return 'mock';
  return cfg.provider;
}
