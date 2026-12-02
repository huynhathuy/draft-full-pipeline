import type { Hono } from 'hono';
import { StyleConflict } from '../pipeline/selected-quantum.js';
import { reviewStyle, scoreStyle, styleState } from '../pipeline/style-run.js';
import { runOf, type RunStore } from '../store/run-store.js';
import { StyleReviewRequest, StyleRunRequest } from '../style/requests.js';
import { parseBody } from './input-guard.js';
import type { AppEnv } from './session.js';

/** Mounted after the parent case/run ownership and CSRF middleware. */
export function styleRoutes(app: Hono<AppEnv>, root: string, store: RunStore, now: () => Date) {
  const path = '/api/cases/:case/runs/:run/style';
  const pending = new Set<string>();
  app.use(path + '/*', async (c, next) => {
    if (c.req.method !== 'POST') return next();
    const key = c.req.param('case') + '/' + c.req.param('run');
    if (pending.has(key)) return c.json({ error: 'A Style submission is already in progress for this run.' }, 409);
    pending.add(key);
    try {
      return await next();
    } finally {
      pending.delete(key);
    }
  });
  app.get(path, async (c) => c.json(await styleState(root, runOf(store, c.req.param('case'), c.req.param('run')))));
  app.post(path + '/score', async (c) => {
    const body = await parseBody(c, StyleRunRequest);
    if (!body.ok) return body.response;
    const run = runOf(store, c.req.param('case')!, c.req.param('run')!);
    try {
      return c.json(await scoreStyle(root, run, body.data, now()), 201);
    } catch (error) {
      if (error instanceof StyleConflict) return c.json({ error: error.message }, 409);
      throw error;
    }
  });
  app.post(path + '/reviews', async (c) => {
    const body = await parseBody(c, StyleReviewRequest);
    if (!body.ok) return body.response;
    const run = runOf(store, c.req.param('case')!, c.req.param('run')!);
    try {
      return c.json(await reviewStyle(root, run, body.data, c.get('user').id, now()), 201);
    } catch (error) {
      if (error instanceof StyleConflict) return c.json({ error: error.message }, 409);
      throw error;
    }
  });
}
