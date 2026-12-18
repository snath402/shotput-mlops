import { useEffect, useState } from "react"

// Fetch JSON from the API & track loading / error state for a component

export function useApi<T>(path: string) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    fetch(path, { credentials: 'include' })
        .then((response) => {
            if (!response.ok) throw new Error(`API returned ${response.status}`)
                return response.json() as Promise<T>
        })
        .then((json) => {
            if (!cancelled) setData(json)
        })
        .catch((err) => {
            if (!cancelled) setError(err.message)
        })
    return () => {
        cancelled = true
    }
    }, [path])

    return { data, error }
}