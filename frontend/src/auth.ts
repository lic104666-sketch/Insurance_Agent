import type { AuthSession } from './types';

const STORAGE_KEY = 'insurance-mall-auth-v2';

export const DEFAULT_SESSION: AuthSession = {
  user: {
    id: 1,
    username: 'heima',
    email: 'heima@example.com',
    displayName: '中国-超哥',
  },
};

export function readSession(): AuthSession | null {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    if (!value) return null;
    const session = JSON.parse(value) as AuthSession;
    if (session.user.id === DEFAULT_SESSION.user.id && session.user.displayName === '黑马-虎哥') {
      session.user.displayName = DEFAULT_SESSION.user.displayName;
    }
    return session;
  } catch {
    window.localStorage.removeItem(STORAGE_KEY);
    return null;
  }
}

export function saveSession(session: AuthSession): void {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
}

export function clearSession(): void {
  window.localStorage.removeItem(STORAGE_KEY);
}
