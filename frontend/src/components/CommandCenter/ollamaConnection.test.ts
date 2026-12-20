import { describe, expect, it, vi } from 'vitest';
import { LABELS, runReconnect, viewFromConnection } from './ollamaConnection';

const conn = (reachable: boolean, active: boolean) => ({
  engine: 'ollama',
  is_cloud: false,
  reachable,
  active,
});

describe('viewFromConnection', () => {
  it('maps server status to the three badge states', () => {
    expect(viewFromConnection(null)).toBe('checking');
    expect(viewFromConnection(conn(true, true))).toBe('connected');
    expect(viewFromConnection(conn(true, false))).toBe('needs-reconnect');
    expect(viewFromConnection(conn(false, false))).toBe('offline');
    // Ollama was in use but has since quit: red, not green.
    expect(viewFromConnection(conn(false, true))).toBe('offline');
  });

  it('uses the agreed labels', () => {
    expect(LABELS.connected).toBe('Ollama 연결됨');
    expect(LABELS['needs-reconnect']).toBe('재연결 필요');
    expect(LABELS.offline).toBe('Ollama 꺼짐');
    expect(LABELS.reconnecting).toBe('재연결 중…');
  });
});

function fakeTime() {
  let now = 0;
  return {
    now: () => now,
    sleep: vi.fn(async (ms: number) => {
      now += ms;
    }),
  };
}

describe('runReconnect', () => {
  it('keeps polling through a server restart until the engine is active', async () => {
    const t = fakeTime();
    const fetchStatus = vi
      .fn()
      .mockRejectedValueOnce(new Error('connection refused'))
      .mockResolvedValueOnce(conn(true, false))
      .mockResolvedValueOnce(conn(true, true));
    const reconnect = vi.fn(async () => ({ status: 'restarting' as const }));

    const result = await runReconnect({ reconnect, fetchStatus, sleep: t.sleep, now: t.now });

    expect(result).toBe('connected');
    expect(reconnect).toHaveBeenCalledTimes(1);
    expect(fetchStatus).toHaveBeenCalledTimes(3);
    expect(t.sleep).toHaveBeenCalledWith(2000);
  });

  it('passes through non-restart answers without polling', async () => {
    const t = fakeTime();
    for (const status of ['connected', 'unreachable', 'unsupported'] as const) {
      const fetchStatus = vi.fn();
      const result = await runReconnect({
        reconnect: async () => ({ status }),
        fetchStatus,
        sleep: t.sleep,
        now: t.now,
      });
      expect(result).toBe(status);
      expect(fetchStatus).not.toHaveBeenCalled();
    }
  });

  it('gives up after 90 seconds', async () => {
    const t = fakeTime();
    const result = await runReconnect({
      reconnect: async () => ({ status: 'restarting' }),
      fetchStatus: async () => {
        throw new Error('down');
      },
      sleep: t.sleep,
      now: t.now,
    });
    expect(result).toBe('timeout');
    expect(t.now()).toBeLessThanOrEqual(92_000);
  });
});
