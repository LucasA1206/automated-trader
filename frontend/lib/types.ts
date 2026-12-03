export type Tab =
  | 'portfolio'
  | 'trades'
  | 'ai-analysis'
  | 'reports'
  | 'logs'
  | 'settings';

export type TradingMode = 'paper' | 'live';

export type GateMode = 'off' | 'shadow' | 'enforce';

export type AuthFetchFn = (url: string, init?: RequestInit) => Promise<Response>;
