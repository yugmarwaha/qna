# Weather Dashboard

Build a single-page dashboard that shows the current weather and a five-day
forecast for a city that the user types in.

## Stack

- React with TypeScript, built with Vite.
- A small Express proxy that calls the weather API, so the API key never
  reaches the browser.

## Task 1: Fix the Cache Bug

The provided proxy caches forecasts in memory, but the cache key uses only the
city name. A search for "Paris" in metric units returns the cached imperial
result from an earlier search. Fix the cache key so it includes both the city
and the unit system, and add a test that fails before the fix.

## Task 2: Add a Loading State

Show a skeleton card while the forecast loads, and show an error message when
the proxy returns an error.

## Submitting

Open a pull request against `main`. The pull request must pass CI.
