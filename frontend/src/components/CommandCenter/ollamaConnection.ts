import type { EngineConnection, ReconnectStatus } from '../../lib/api';

export type OllamaView = 'checking' | 'connected' | 'needs-reconnect' | 'offline' | 'reconnecting';

export const LABELS: Record<OllamaView, string> = {
  checking: 'Ollama 확인 중',
  connected: 'Ollama 연결됨',
  'needs-reconnect': '재연결 필요',
  offline: 'Ollama 꺼짐',
  reconnecting: '재연결 중…',
};

export const TITLES: Record<OllamaView, string> = {
  checking: '로컬 모델(Ollama) 연결 상태를 확인하는 중입니다',
  connected: '로컬 모델(Ollama)로 답변 중입니다 — 클릭하면 상태를 다시 확인합니다',
  'needs-reconnect': 'Ollama는 켜져 있지만 다른 엔진을 쓰는 중입니다 — 클릭하면 서버를 재시작해 다시 연결합니다',
  offline: 'Ollama가 응답하지 않습니다 — 맥에서 Ollama 앱을 켜 주세요',
  reconnecting: '서버를 재시작하는 중입니다 (5~10초)',
};

export const OFFLINE_HINT = '맥에서 Ollama를 먼저 켜 주세요';

export function viewFromConnection(conn: EngineConnection | null): OllamaView {
  if (!conn) return 'checking';
  if (!conn.reachable) return 'offline';
  return conn.active ? 'connected' : 'needs-reconnect';
}

export type ReconnectResult = Exclude<ReconnectStatus, 'restarting'> | 'timeout';

interface ReconnectDeps {
  reconnect: () => Promise<{ status: ReconnectStatus }>;
  fetchStatus: () => Promise<EngineConnection>;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
  intervalMs?: number;
  timeoutMs?: number;
}

/**
 * Ask the server to reconnect; when it restarts, poll until the default engine
 * is in use. Fetch failures while polling are expected (the server is down for
 * a few seconds mid-restart) and are not errors.
 */
export async function runReconnect({
  reconnect,
  fetchStatus,
  sleep = (ms) => new Promise((r) => setTimeout(r, ms)),
  now = () => Date.now(),
  intervalMs = 2000,
  timeoutMs = 90_000,
}: ReconnectDeps): Promise<ReconnectResult> {
  const { status } = await reconnect();
  if (status !== 'restarting') return status;

  const deadline = now() + timeoutMs;
  while (now() < deadline) {
    await sleep(intervalMs);
    try {
      if (viewFromConnection(await fetchStatus()) === 'connected') return 'connected';
    } catch {
      // Server is restarting; keep waiting.
    }
  }
  return 'timeout';
}
