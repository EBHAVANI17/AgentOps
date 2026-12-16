# AgentOps Go Edge Gateway

A lightweight Go edge reverse proxy and per-IP token-bucket rate limiter that sits in front of the Python FastAPI AgentOps runtime (`http://127.0.0.1:8010`).

## Features
- `/gateway/health` endpoint reporting gateway & upstream status
- Per-IP token-bucket rate limiting (returns RFC 7807 `429 Too Many Requests`)
- Automatic `X-Gateway-Request-Id` injection for end-to-end request tracing

## Run & Test (requires Go 1.22+)
```powershell
cd services/gateway-go
go test ./...
go run .
```
