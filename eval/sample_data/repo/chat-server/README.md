# Chat Server

A real-time group chat. Clients connect over WebSockets; the server keeps
rooms, presence and message history.

## Task 1: Rooms and Messages

Implement `join`, `leave` and `send` over the WebSocket protocol in
`docs/realtime.md`.

## Task 2: Keep the CI Pipeline Green

Every pull request runs three checks, and all three must pass before a reviewer
can approve it:

1. `npm run lint` (ESLint with the provided config).
2. `npm run typecheck` (`tsc --noEmit`).
3. `npm test` (Vitest unit tests and the WebSocket integration tests).

A pull request with a red pipeline is not reviewed.
