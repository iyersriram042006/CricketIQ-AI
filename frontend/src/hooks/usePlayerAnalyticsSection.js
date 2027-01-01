import { useEffect, useState } from "react";
import api from "../services/api";
import { getApiErrorMessage, isCanceledError, isObjectArray, isPlainObject } from "../utils/errors";

const empty = (array) => ({ data: array ? [] : null, loading: true, error: null });

// Cache is owned by one keyed profile instance. Only the three small overview objects use it.
export function usePlayerAnalyticsSection(url, label, { array = false, validate, cache } = {}) {
  const [state, setState] = useState(() => {
    const cached = cache?.get(url);
    return cached ? { data: cached, loading: false, error: null, key: url } : { ...empty(array), key: url };
  });
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const cached = revision === 0 ? cache?.get(url) : undefined;
    if (cached) {
      setState({ data: cached, loading: false, error: null, key: url });
      return undefined;
    }
    const controller = new AbortController();
    let active = true;
    setState({ ...empty(array), key: url });
    api.get(url, { signal: controller.signal }).then(({ data }) => {
      if (!active) return;
      const valid = (array ? isObjectArray(data) : isPlainObject(data)) && (!validate || validate(data));
      if (!valid) {
        setState({ data: array ? [] : null, loading: false, error: "Unable to load data. Please try again.", key: url });
        return;
      }
      if (cache) cache.set(url, data);
      setState({ data, loading: false, error: null, key: url });
    }).catch((error) => {
      if (!active || isCanceledError(error)) return;
      setState({ data: array ? [] : null, loading: false, error: getApiErrorMessage(error, label), key: url });
    });
    return () => { active = false; controller.abort(); };
  }, [url, label, array, validate, cache, revision]);

  return [state.key === url ? state : empty(array), () => { cache?.delete(url); setRevision((value) => value + 1); }];
}
