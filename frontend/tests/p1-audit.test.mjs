import assert from "node:assert/strict";
import test from "node:test";
import {
  ApiError,
  drainSseFrames,
  fetchMemories,
  streamChat,
} from "../lib/api.ts";
import {
  reconcileRefreshedAuth,
  refreshAnonymousSession,
} from "../lib/supabase.ts";
import {
  canAutoLoad,
  createMemoryLoadGuard,
  onDrawerClosed,
  onLoadFailure,
  onLoadStart,
  onLoadSuccess,
  syncGuardIdentity,
} from "../lib/memoryLoadGuard.ts";

function makeByteByByteStream(text) {
  const bytes = new TextEncoder().encode(text);
  let i = 0;
  return new ReadableStream({
    pull(controller) {
      if (i >= bytes.length) {
        controller.close();
        return;
      }
      controller.enqueue(bytes.slice(i, i + 1));
      i += 1;
    },
  });
}

function mockFetchOnce(handler) {
  const orig = globalThis.fetch;
  globalThis.fetch = handler;
  return () => {
    globalThis.fetch = orig;
  };
}

test("drainSseFrames preserves trailing CR across split CRLF chunk boundaries", () => {
  const first = drainSseFrames("data: a\r", false);
  assert.deepEqual(first.frames, []);
  assert.equal(first.remainder, "data: a\r");

  const second = drainSseFrames(first.remainder + "\n\r", false);
  assert.deepEqual(second.frames, []);
  assert.equal(second.remainder, "data: a\n\r");

  const third = drainSseFrames(second.remainder + "\ndata: b\r\n\r\n", false);
  assert.deepEqual(third.frames, ["data: a", "data: b"]);
  assert.equal(third.remainder, "");
});

test("streamChat parses byte-by-byte CRLF SSE splits cleanly", async () => {
  const payload =
    'data: {"token":"The ","citations":["letters.md"],"memory_hits_count":1,"message_id":"msg-1"}\r\n\r\n' +
    'data: {"token":"corridor.","citations":["letters.md"],"memory_hits_count":1,"message_id":"msg-1"}\r\n\r\n' +
    "data: [DONE]\r\n\r\n";

  const restore = mockFetchOnce(
    async () =>
      new Response(makeByteByByteStream(payload), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
  );

  try {
    const tokens = [];
    const result = await streamChat({
      message: "Hello",
      sessionId: "s1",
      accessToken: "tok-1",
      onDelta: (d) => tokens.push(d.token),
    });

    assert.equal(tokens.join(""), "The corridor.");
    assert.equal(result.messageId, "msg-1");
    assert.deepEqual(result.citations, ["letters.md"]);
    assert.equal(result.memoryHitsCount, 1);
    assert.equal(result.truncated, false);
  } finally {
    restore();
  }
});

test("streamChat rejects malformed JSON frame even when followed by [DONE]", async () => {
  const payload =
    'data: {"token":"ok","citations":[],"memory_hits_count":0,"message_id":"m1"}\r\n\r\n' +
    "data: {not-valid-json\r\n\r\n" +
    "data: [DONE]\r\n\r\n";

  const restore = mockFetchOnce(
    async () =>
      new Response(makeByteByByteStream(payload), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
  );

  try {
    await assert.rejects(
      () =>
        streamChat({
          message: "Hello",
          sessionId: "s1",
          accessToken: null,
          onDelta: () => {},
        }),
      (err) => err instanceof ApiError && err.code === "stream_interrupted"
    );
  } finally {
    restore();
  }
});

test("streamChat rejects [DONE] with zero visible output", async () => {
  const payload =
    'data: {"token":"","citations":[],"memory_hits_count":0,"message_id":"m1"}\n\n' +
    "data: [DONE]\n\n";

  const restore = mockFetchOnce(
    async () =>
      new Response(makeByteByByteStream(payload), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
  );

  try {
    await assert.rejects(
      () =>
        streamChat({
          message: "Hello",
          sessionId: "s1",
          accessToken: null,
          onDelta: () => {},
        }),
      (err) => err instanceof ApiError && err.code === "stream_interrupted"
    );
  } finally {
    restore();
  }
});

test("streamChat surfaces provider truncation via finish_reason and error event", async () => {
  const payloadA =
    'data: {"token":"Partial","citations":[],"memory_hits_count":0,"message_id":"m2","finish_reason":"length"}\n\n' +
    "data: [DONE]\n\n";

  let restore = mockFetchOnce(
    async () =>
      new Response(makeByteByByteStream(payloadA), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
  );

  try {
    const result = await streamChat({
      message: "Hello",
      sessionId: "s1",
      accessToken: null,
      onDelta: () => {},
    });
    assert.equal(result.truncated, true);
  } finally {
    restore();
  }

  const payloadB =
    'data: {"token":"Partial","citations":[],"memory_hits_count":0,"message_id":"m3"}\n\n' +
    'event: error\ndata: {"code":"truncated","message_id":"m3"}\n\n';

  restore = mockFetchOnce(
    async () =>
      new Response(makeByteByByteStream(payloadB), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
  );

  try {
    await assert.rejects(
      () =>
        streamChat({
          message: "Hello",
          sessionId: "s1",
          accessToken: null,
          onDelta: () => {},
        }),
      (err) => err instanceof ApiError && err.code === "stream_truncated"
    );
  } finally {
    restore();
  }
});

test("refreshAnonymousSession returns full session and reconcileRefreshedAuth detects identity changes", async () => {
  const fakeClientRefresh = {
    auth: {
      refreshSession: async () => ({
        data: { session: { access_token: "tok-2", user: { id: "anon-A" } } },
        error: null,
      }),
      signOut: async () => ({ error: null }),
      signInAnonymously: async () => ({ data: { session: null }, error: null }),
    },
  };

  const same = await refreshAnonymousSession(fakeClientRefresh);
  assert.deepEqual(same, { accessToken: "tok-2", userId: "anon-A" });

  const sameReconciled = reconcileRefreshedAuth(
    { status: "ready", accessToken: "tok-1", userId: "anon-A" },
    same
  );
  assert.equal(sameReconciled.identityChanged, false);
  assert.equal(sameReconciled.nextAuth.accessToken, "tok-2");

  const fakeClientFallback = {
    auth: {
      refreshSession: async () => ({
        data: { session: null },
        error: new Error("expired"),
      }),
      signOut: async () => ({ error: null }),
      signInAnonymously: async () => ({
        data: { session: { access_token: "tok-b", user: { id: "anon-B" } } },
        error: null,
      }),
    },
  };

  const switched = await refreshAnonymousSession(fakeClientFallback);
  assert.deepEqual(switched, { accessToken: "tok-b", userId: "anon-B" });

  const switchedReconciled = reconcileRefreshedAuth(
    { status: "ready", accessToken: "tok-2", userId: "anon-A" },
    switched
  );
  assert.equal(switchedReconciled.identityChanged, true);
  assert.equal(switchedReconciled.nextAuth.userId, "anon-B");
});

test("fetchMemories retries 401 once and memoryLoadGuard halts auto-reload on terminal auth failure", async () => {
  let fetchCalls = 0;
  let refreshCalls = 0;
  const restore = mockFetchOnce(async () => {
    fetchCalls += 1;
    return new Response("unauthorized", { status: 401 });
  });

  try {
    await assert.rejects(
      () =>
        fetchMemories("expired-tok", async () => {
          refreshCalls += 1;
          return "refreshed-tok";
        }),
      (err) => err instanceof ApiError && err.status === 401
    );
    assert.equal(fetchCalls, 2);
    assert.equal(refreshCalls, 1);
  } finally {
    restore();
  }

  let guard = createMemoryLoadGuard("anon-A");
  assert.equal(canAutoLoad(guard, true, true), true);

  guard = onLoadStart(guard, false);
  guard = onLoadFailure(guard, true);
  assert.equal(canAutoLoad(guard, true, true), false);

  // Closing and reopening drawer does not re-trigger an infinite 401 loop.
  guard = onDrawerClosed(guard);
  assert.equal(canAutoLoad(guard, true, true), false);

  // Manual retry allows one explicit attempt.
  guard = onLoadStart(guard, true);
  assert.equal(guard.authFailed, false);
  guard = onLoadSuccess(guard);
  assert.equal(canAutoLoad(guard, true, true), false);

  // Changing identity resets guard cleanly.
  const synced = syncGuardIdentity(guard, "anon-B");
  assert.equal(synced.identityChanged, true);
  assert.equal(canAutoLoad(synced.state, true, true), true);
});
