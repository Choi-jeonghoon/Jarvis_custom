import { beforeEach, describe, expect, it, vi } from 'vitest';

class MemoryStorage {
  private store = new Map<string, string>();
  getItem(key: string): string | null {
    return this.store.get(key) ?? null;
  }
  setItem(key: string, value: string): void {
    this.store.set(key, String(value));
  }
  removeItem(key: string): void {
    this.store.delete(key);
  }
}

vi.mock('./api', () => ({
  synthesizeSpeech: vi.fn(),
  fetchTtsHealth: vi.fn(async () => ({ available: false })),
}));

const cancel = vi.fn();

async function load() {
  vi.resetModules();
  vi.stubGlobal('localStorage', new MemoryStorage());
  vi.stubGlobal('window', {
    speechSynthesis: {
      cancel,
      // Finish each utterance at once so the browser fallback resolves.
      speak: vi.fn((u: { onend?: () => void }) => u.onend?.()),
      getVoices: () => [],
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    },
    setTimeout,
    clearTimeout,
  });
  vi.stubGlobal(
    'SpeechSynthesisUtterance',
    class {
      lang = '';
      pitch = 1;
      voice: unknown = null;
      onend?: () => void;
      onerror?: () => void;
      constructor(public text: string) {}
    },
  );
  const store = await import('./store');
  const tts = await import('./tts');
  const voice = await import('./voice');
  const ensureHealth = vi.fn(async () => {});
  const stop = vi.fn();
  tts.useTtsStore.setState({ ensureHealth, stop, available: false });
  return { store, tts, voice, ensureHealth, stop };
}

beforeEach(() => {
  cancel.mockClear();
});

describe('voice mute', () => {
  it('is off by default', async () => {
    const { store, voice } = await load();
    expect(store.useAppStore.getState().settings.voiceMuted).toBe(false);
    expect(voice.isVoiceMuted()).toBe(false);
  });

  it('speakText makes no sound while muted', async () => {
    const { voice, ensureHealth } = await load();
    voice.setVoiceMuted(true);
    await voice.speakText('안녕하세요', '');
    expect(ensureHealth).not.toHaveBeenCalled();
  });

  it('speakCaptions makes no sound while muted', async () => {
    const { voice, ensureHealth } = await load();
    voice.setVoiceMuted(true);
    await voice.speakCaptions(['첫 문장입니다.', '둘째 문장입니다.'], '');
    expect(ensureHealth).not.toHaveBeenCalled();
    expect(voice.useVoiceStore.getState().talking).toBe(false);
  });

  it('muting stops what is being spoken and is saved', async () => {
    const { store, voice, stop } = await load();
    voice.setVoiceMuted(true);
    expect(stop).toHaveBeenCalled();
    expect(cancel).toHaveBeenCalled();
    expect(store.useAppStore.getState().settings.voiceMuted).toBe(true);
    expect(JSON.parse(localStorage.getItem('openjarvis-settings') ?? '{}').voiceMuted).toBe(true);
  });

  it('unmuting lets speech through again', async () => {
    const { voice, ensureHealth } = await load();
    voice.setVoiceMuted(true);
    voice.setVoiceMuted(false);
    await voice.speakText('다시 말합니다', '');
    expect(ensureHealth).toHaveBeenCalled();
  });
});
