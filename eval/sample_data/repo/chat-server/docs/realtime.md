# Real-time architecture

## The parts

- **Gateway**: the Node.js process that holds one WebSocket per client.
- **Redis**: holds the live state. It stores who is online in each room and
  relays new messages between gateway processes with pub/sub. Nothing in Redis
  is permanent; a restart clears it.
- **PostgreSQL**: holds the permanent record. Every message is written to the
  `messages` table before the gateway broadcasts it.

## Message flow

1. A client sends `{"type": "send", "room": "...", "text": "..."}`.
2. The gateway validates the message and inserts it into PostgreSQL.
3. The gateway publishes the stored message on the room's Redis channel.
4. Every gateway subscribed to that channel pushes it to its connected clients.

## Reconnects

A client that reconnects sends the id of the last message it saw. The gateway
reads the missed messages from PostgreSQL, not from Redis.
