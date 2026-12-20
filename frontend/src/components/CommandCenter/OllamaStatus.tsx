import { useCallback, useEffect, useRef, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { fetchEngineConnection, reconnectEngine, type EngineConnection } from '../../lib/api';
import { LABELS, OFFLINE_HINT, TITLES, runReconnect, viewFromConnection } from './ollamaConnection';

const POLL_MS = 30_000;
const NOTICE_MS = 5_000;

const RESULT_NOTICE = {
  unreachable: OFFLINE_HINT,
  unsupported: '이 실행 방식은 자동 재시작을 지원하지 않습니다. 서버를 직접 재시작해 주세요.',
  timeout: '재연결이 늦어지고 있어요. 잠시 후 상태를 다시 확인해 주세요.',
} as const;

/**
 * Top-bar badge next to the Claude toggle: shows whether the local default
 * engine (Ollama) is up and actually in use, and reconnects on click by
 * restarting the server when it was started before Ollama.
 */
export function OllamaStatus() {
  const [conn, setConn] = useState<EngineConnection | null>(null);
  const [reconnecting, setReconnecting] = useState(false);
  const [notice, setNotice] = useState('');
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const refresh = useCallback(async () => {
    try {
      setConn(await fetchEngineConnection());
    } catch {
      // Server unreachable: the top-bar status already reports that.
    }
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(() => {
      if (!reconnecting) refresh();
    }, POLL_MS);
    return () => clearInterval(id);
  }, [refresh, reconnecting]);

  useEffect(() => () => clearTimeout(noticeTimer.current), []);

  const showNotice = (text: string) => {
    setNotice(text);
    clearTimeout(noticeTimer.current);
    noticeTimer.current = setTimeout(() => setNotice(''), NOTICE_MS);
  };

  if (conn?.is_cloud) return null;

  const view = reconnecting ? 'reconnecting' : viewFromConnection(conn);

  const onClick = async () => {
    if (view === 'reconnecting') return;
    if (view === 'offline') {
      showNotice(OFFLINE_HINT);
      refresh();
      return;
    }
    if (view !== 'needs-reconnect') {
      refresh();
      return;
    }
    setReconnecting(true);
    setNotice('');
    try {
      const result = await runReconnect({
        reconnect: reconnectEngine,
        fetchStatus: fetchEngineConnection,
      });
      if (result !== 'connected') showNotice(RESULT_NOTICE[result]);
    } catch {
      showNotice('재연결 요청에 실패했습니다. 잠시 후 다시 시도해 주세요.');
    } finally {
      setReconnecting(false);
      refresh();
    }
  };

  return (
    <div className="cc-claude-wrap">
      <button
        type="button"
        className={`cc-claude-toggle cc-ollama-btn is-${view}`}
        onClick={onClick}
        disabled={view === 'reconnecting'}
        aria-busy={view === 'reconnecting'}
        title={TITLES[view]}
      >
        {view === 'reconnecting' ? (
          <RefreshCw size={14} className="cc-ollama-spin" aria-hidden="true" />
        ) : (
          <i className="cc-ollama-dot" aria-hidden="true" />
        )}
        <span>{LABELS[view]}</span>
      </button>
      {notice && (
        <div className="cc-claude-error" role="alert">
          {notice}
        </div>
      )}
    </div>
  );
}
