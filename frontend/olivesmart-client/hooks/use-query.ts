"use client";

import { useEffect, useEffectEvent, useState } from "react";

interface Result<T> {
  key: string | null;
  data?: T;
  error?: unknown;
}

const POLL_MS = 3000;

/** Loads `fn` whenever `key` changes; polls while `pollWhile` returns true. */
export function useQuery<T>(
  key: string | null,
  fn: () => Promise<T>,
  pollWhile?: (data: T) => boolean,
) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result<T>>({ key: null });
  const run = useEffectEvent(fn);
  const shouldPoll = useEffectEvent((data: T) => pollWhile?.(data) ?? false);

  useEffect(() => {
    if (key === null) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = () => {
      run().then(
        (data) => {
          if (!active) return;
          setResult({ key, data });
          if (shouldPoll(data)) timer = setTimeout(load, POLL_MS);
        },
        (error: unknown) => {
          if (active) setResult({ key, error });
        },
      );
    };
    load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [key, attempt]);

  const current = key !== null && result.key === key;
  return {
    data: current ? result.data : undefined,
    error: current ? result.error : undefined,
    loading: key !== null && !current,
    reload: () => {
      setResult({ key: null });
      setAttempt((n) => n + 1);
    },
  };
}
