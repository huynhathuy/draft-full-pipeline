/** Stable across browsers and Node, including JSON objects reloaded from PostgreSQL. */
export async function fingerprint(value: unknown) {
  const json = JSON.stringify(value, (_, entry: unknown) => {
    if (!entry || typeof entry !== 'object' || Array.isArray(entry)) return entry;
    return Object.fromEntries(Object.entries(entry).sort(([left], [right]) => left < right ? -1 : left === right ? 0 : 1));
  });
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(json));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('');
}
