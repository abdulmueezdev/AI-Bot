export type MemoryLoadGuardState = {
  userId: string | null;
  attempts: number;
  authFailed: boolean;
  loadedForOpen: boolean;
};

export const MAX_AUTO_LOAD_ATTEMPTS = 1;

export function createMemoryLoadGuard(
  userId: string | null = null
): MemoryLoadGuardState {
  return {
    userId,
    attempts: 0,
    authFailed: false,
    loadedForOpen: false,
  };
}

export function syncGuardIdentity(
  state: MemoryLoadGuardState,
  userId: string | null
): { state: MemoryLoadGuardState; identityChanged: boolean } {
  if (userId === state.userId) {
    return { state, identityChanged: false };
  }
  return {
    state: createMemoryLoadGuard(userId),
    identityChanged: true,
  };
}

export function onDrawerClosed(
  state: MemoryLoadGuardState
): MemoryLoadGuardState {
  return { ...state, loadedForOpen: false };
}

export function canAutoLoad(
  state: MemoryLoadGuardState,
  open: boolean,
  authReady: boolean
): boolean {
  return (
    open &&
    authReady &&
    !state.authFailed &&
    !state.loadedForOpen &&
    state.attempts < MAX_AUTO_LOAD_ATTEMPTS
  );
}

export function onLoadStart(
  state: MemoryLoadGuardState,
  manual = false
): MemoryLoadGuardState {
  return {
    ...state,
    loadedForOpen: true,
    attempts: manual ? 1 : state.attempts + 1,
    authFailed: manual ? false : state.authFailed,
  };
}

export function onLoadFailure(
  state: MemoryLoadGuardState,
  isAuthError: boolean
): MemoryLoadGuardState {
  return {
    ...state,
    loadedForOpen: true,
    authFailed: isAuthError ? true : state.authFailed,
  };
}

export function onLoadSuccess(
  state: MemoryLoadGuardState
): MemoryLoadGuardState {
  return {
    ...state,
    loadedForOpen: true,
    authFailed: false,
  };
}
