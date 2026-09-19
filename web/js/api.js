// The only place that talks to the server.
//
// Every computational response carries `X-Plastivore-Layer` and
// `X-Plastivore-Compute-Ms`, and those two headers are read HERE, on every
// single call, so the header strip cannot drift out of step with reality.
//
// Timing is never cached. If the numbers in the strip stop jittering between
// identical requests, something is memoising Layer B and that is a bug, not an
// optimisation.

const JSON_HEADERS = { 'Content-Type': 'application/json' };

export class ApiError extends Error {
  constructor(status, payload, path) {
    super(payload && payload.error ? payload.error : `HTTP ${status} on ${path}`);
    this.name = 'ApiError';
    this.status = status;
    this.payload = payload || {};
    this.path = path;
  }

  /** 409 is the validation gate refusing, which is a designed state. */
  get isGateLock() {
    return this.status === 409;
  }
}

let listener = null;

/** main.js registers one listener; every response updates the header strip. */
export function onLayer(fn) {
  listener = fn;
}

function readLayerHeaders(res, wallMs) {
  const layer = res.headers.get('X-Plastivore-Layer');
  const raw = res.headers.get('X-Plastivore-Compute-Ms');
  const info = {
    layer: layer || null,
    computeMs: raw === null ? null : Number(raw),
    wallMs,
    at: Date.now(),
  };
  if (listener && info.layer) listener(info);
  return info;
}

async function request(method, path, body) {
  const t0 = performance.now();
  let res;
  try {
    res = await fetch(path, {
      method,
      headers: body === undefined ? undefined : JSON_HEADERS,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (cause) {
    // The server is not running, or it died mid-demo. Say which.
    throw new ApiError(0, { error: `cannot reach the server at ${path}` }, path);
  }
  const wallMs = performance.now() - t0;
  const info = readLayerHeaders(res, wallMs);

  const type = res.headers.get('Content-Type') || '';
  let payload;
  if (type.includes('json')) {
    payload = await res.json();
  } else {
    payload = await res.text();
  }

  if (!res.ok) throw new ApiError(res.status, payload, path);
  if (payload && typeof payload === 'object' && !Array.isArray(payload)) {
    Object.defineProperty(payload, '_layer', { value: info, enumerable: false });
  }
  return payload;
}

const get = (p) => request('GET', p, undefined);
const post = (p, b) => request('POST', p, b === undefined ? {} : b);

export const api = {
  health: () => get('/api/health'),
  scaffolds: () => get('/api/scaffolds'),
  scaffold: (id) => get(`/api/scaffolds/${id}`),
  structureUrl: (id) => `/api/scaffolds/${id}/structure`,
  benchmark: () => get('/api/benchmark'),
  gate: () => get('/api/gate'),
  lcaParams: () => get('/api/lca/params'),
  provenance: () => get('/api/provenance'),
  jobs: () => get('/api/jobs'),
  job: (id) => get(`/api/jobs/${id}`),

  runGate: (scaffold = 'ispetase_wt') => post('/api/gate/run', { scaffold }),
  design: (payload) => post('/api/design', payload),
  // Behind the same 409 as /api/design: a file a lab could act on is a
  // stronger claim than a screen, not a weaker one.
  export: (payload) => post('/api/export', payload),
  ingestSequence: (sequence) => post('/api/sequence/ingest', { sequence }),
  recompute: (payload) => post('/api/recompute', payload || {}),
  verifyProvenance: () => post('/api/provenance/verify', {}),
  cancelJob: (id) => post(`/api/jobs/${id}/cancel`, {}),
};

// --------------------------------------------------------------------------
// SSE
// --------------------------------------------------------------------------

/**
 * Follows a job. `EventSource` handles `Last-Event-ID` and reconnection for
 * free, which is the whole reason the server emits ids: a projector cable
 * knocked loose mid-scan reconnects and catches up rather than restarting.
 */
export function followJob(jobId, handlers = {}) {
  const src = new EventSource(`/api/jobs/${jobId}/events`);
  const on = (name, fn) => fn && src.addEventListener(name, (e) => {
    let data = {};
    try { data = JSON.parse(e.data); } catch { data = { raw: e.data }; }
    fn(data, e);
  });

  // The server emits exactly these: stage, progress, state, traceback, close.
  // NOTE there is no server event named `error`: on EventSource that name is
  // the TRANSPORT error, so listening for it would conflate a failed job with
  // a dropped connection. A failed job arrives as state = "failed".
  on('stage', handlers.stage);
  on('progress', handlers.progress);
  on('state', handlers.state);
  on('traceback', handlers.traceback);
  on('close', (data, e) => {
    src.close();
    handlers.close && handlers.close(data, e);
  });
  src.onerror = () => {
    // EventSource retries on its own; only report if it has given up.
    if (src.readyState === EventSource.CLOSED && handlers.dropped) {
      handlers.dropped();
    }
  };
  return src;
}

export default api;
