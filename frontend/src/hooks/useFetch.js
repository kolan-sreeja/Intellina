import { useCallback, useEffect, useState } from "react";
import api, { errMsg } from "../services/api";

export default function useFetch(url) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const reload = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try { setData((await api.get(url)).data); setError(null); }
    catch (e) { setError(errMsg(e)); }
    finally { setLoading(false); }
  }, [url]);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload };
}
