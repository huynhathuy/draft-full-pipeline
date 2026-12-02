import { z } from 'zod';
import { characteristics, importanceLevels } from './preview.js';
import { styleConfigSchema } from './results.js';

export const artifactSha = z.string().regex(/^[a-f0-9]{64}$/);
const characteristic = z.enum(characteristics);
const priority = z.strictObject({ characteristic, importance: z.enum(importanceLevels), mustHave: z.boolean() });
const allocation = z.strictObject({
  decision: z.enum(['keep', 'remove']),
  mapping: z.array(characteristic).max(characteristics.length),
  reason: z.string().trim().min(1).max(1500),
}).refine((item) => (item.decision === 'keep') === (item.mapping.length > 0), { message: 'Map a kept objective and leave a removed one unmapped.' });

export const StyleRunRequest = z.strictObject({
  artifactSha256: artifactSha,
  input: z.strictObject({
    allocations: z.record(z.string().min(1).max(500), allocation),
    priorities: z.record(z.string().min(1).max(200), z.array(priority).max(characteristics.length)),
    context: z.string().max(4000),
  }),
  config: styleConfigSchema.optional(),
});
export type StyleRunRequest = z.infer<typeof StyleRunRequest>;

export const StyleReviewRequest = z.strictObject({
  artifactSha256: artifactSha,
  styleRunId: z.string().regex(/^style-[a-f0-9]{16}$/),
  bundle: z.string().min(1).max(80),
  decision: z.enum(['accept', 'reject']),
  rationale: z.string().trim().min(1).max(1500),
});
export type StyleReviewRequest = z.infer<typeof StyleReviewRequest>;
