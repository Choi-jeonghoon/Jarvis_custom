import { Volume2, VolumeX } from 'lucide-react';
import { useAppStore } from '../../lib/store';
import { setVoiceMuted } from '../../lib/voice';

/**
 * Top-bar mute: silences every spoken output (typed/voice replies, the wake
 * greeting, autoplay) and cuts off speech in progress. The microphone keeps
 * listening; answers still appear on screen.
 */
export function VoiceMuteToggle() {
  const muted = useAppStore((s) => s.settings.voiceMuted);

  return (
    <button
      type="button"
      role="switch"
      aria-checked={!muted}
      className={`cc-claude-toggle cc-voice-mute ${muted ? 'is-muted' : 'on'}`}
      onClick={() => setVoiceMuted(!muted)}
      title={muted ? '음성 꺼짐 — 클릭하면 자비스가 다시 소리 내어 답합니다' : '음성 켜짐 — 클릭하면 모든 음성을 끕니다 (답은 화면에 계속 표시)'}
    >
      {muted ? <VolumeX size={14} aria-hidden="true" /> : <Volume2 size={14} aria-hidden="true" />}
      <span>{muted ? '음성 꺼짐' : '음성 켜짐'}</span>
    </button>
  );
}
