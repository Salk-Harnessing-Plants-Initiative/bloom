/** A Supabase client for the genome browser's read tests: each `from(table)` or `rpc(fn, args)`
 * records its calls and is answered per table or function by the test. */

export type FakeAnswer = { data?: unknown; error?: unknown; count?: number | null };

export interface FakeQuery {
  target: string;
  calls: unknown[][];
}

export function fakeSupabase(answer: (target: string, calls: unknown[][]) => FakeAnswer) {
  const queries: FakeQuery[] = [];
  const query = (target: string, first: unknown[]) => {
    const q: FakeQuery = { target, calls: [first] };
    queries.push(q);
    const settle = () => Promise.resolve({ data: null, error: null, count: null, ...answer(target, q.calls) });
    const chain: Record<string, unknown> = {
      then: (ok: (v: FakeAnswer) => unknown, fail?: (e: unknown) => unknown) => settle().then(ok, fail),
    };
    for (const step of ["select", "eq", "ilike", "is", "in", "order", "limit"]) {
      chain[step] = (...args: unknown[]) => {
        q.calls.push([step, ...args]);
        return chain;
      };
    }
    chain.maybeSingle = () => {
      q.calls.push(["maybeSingle"]);
      return settle();
    };
    return chain;
  };
  const supabase = {
    from: (table: string) => query(table, ["from", table]),
    rpc: (fn: string, args: unknown) => query(fn, ["rpc", fn, args]),
  };
  return { supabase: supabase as never, queries };
}

/** Whether `calls` holds exactly `call`. */
export const called = (calls: unknown[][], ...call: unknown[]) =>
  calls.some((c) => JSON.stringify(c) === JSON.stringify(call));
