export type Tab =
  | 'portfolio'
  | 'trades'
  | 'ai-analysis'
  | 'monitoring'
  | 'reports'
  | 'logs'
  | 'settings';

export type TradingMode = 'paper' | 'live';

export type GateMode = 'off' | 'shadow' | 'enforce';

export type DeRiskLevel = 0 | 1 | 2 | 3;

export type AuthFetchFn = (url: string, init?: RequestInit) => Promise<Response>;
