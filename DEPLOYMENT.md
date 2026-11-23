# Deployment Information

> ⏳ **TRẠNG THÁI: CHƯA DEPLOY LÊN CLOUD.**
> Deploy Railway/Render cần đăng nhập tài khoản cá nhân (OAuth/CLI) và tạo project trên dashboard, nên chưa thực hiện được từ môi trường tự động. Mục **Public URL** bên dưới để trống có chủ đích — **không điền URL giả**. Cấu hình đã sẵn sàng và image đã được kiểm chứng ở local (xem `MISSION_ANSWERS.md`, Part 2/4/5).

## Public URL

```
TODO: https://<your-service>.up.railway.app     (hoặc https://<your-service>.onrender.com)
```

## Platform

Railway (khuyến nghị — `railway.toml`) hoặc Render (`render.yaml` đã khai báo sẵn cả web service lẫn Redis).

## Các bước deploy

### Cách 1 — Render (Blueprint, tự tạo cả Redis)

1. Push repo lên GitHub (public, hoặc cấp quyền cho giảng viên).
2. Render Dashboard → **New → Blueprint** → chọn repo → Render đọc [`render.yaml`](render.yaml): web service Docker + Redis `agent-redis` (`REDIS_URL` được nối tự động qua `fromService`).
3. `AGENT_API_KEY` và `JWT_SECRET` được Render **tự sinh** (`generateValue: true`) → xem trong tab *Environment*.

### Cách 2 — Railway

```bash
npm i -g @railway/cli
railway login
railway init
railway add --database redis          # tạo Redis, Railway cấp biến REDIS_URL
railway variables set ENVIRONMENT=production \
  AGENT_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')" \
  JWT_SECRET="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')" \
  RATE_LIMIT_PER_MINUTE=10 MONTHLY_BUDGET_USD=10 LOG_LEVEL=INFO
# Trong dashboard: biến REDIS_URL của service agent = ${{Redis.REDIS_URL}}
railway up
railway domain                        # in ra public URL
```

> Với `ENVIRONMENT=production`, app **từ chối khởi động** nếu `AGENT_API_KEY`/`JWT_SECRET` còn là giá trị mặc định (`Settings.validate()`).

## Environment Variables Set

| Biến | Giá trị | Ghi chú |
|---|---|---|
| `PORT` | do platform inject | app đọc từ env |
| `REDIS_URL` | từ Redis plugin | state: rate limit, cost, history |
| `AGENT_API_KEY` | chuỗi ngẫu nhiên ≥ 32 ký tự | **không** dùng key mặc định |
| `JWT_SECRET` | chuỗi ngẫu nhiên | |
| `ENVIRONMENT` | `production` | bật validate secret, tắt `/docs` |
| `RATE_LIMIT_PER_MINUTE` | `10` | |
| `MONTHLY_BUDGET_USD` | `10` | |
| `LOG_LEVEL` | `INFO` | |

## Test Commands (chạy sau khi có URL)

```bash
export URL=https://<your-service>...      # điền URL thật
export KEY=<AGENT_API_KEY>

# Health check → 200
curl $URL/health
# {"status":"ok","version":"1.0.0","instance":"...","uptime_seconds":...}

# Không có key → 401
curl -s -o /dev/null -w "%{http_code}\n" -X POST $URL/ask \
  -H "Content-Type: application/json" -d '{"user_id":"test","question":"Hello"}'

# Có key → 200
curl -X POST $URL/ask -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"user_id":"test","question":"Hello"}'

# Rate limit → 9 lần 200 rồi 429
for i in $(seq 1 15); do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST $URL/ask -H "X-API-Key: $KEY" \
    -H "Content-Type: application/json" -d '{"user_id":"spam","question":"test"}'
done
```

Cùng bộ test đã chạy thật ở local qua Nginx: [`reports/lab06_smoke_test.txt`](reports/lab06_smoke_test.txt) (có thể chạy lại bằng `BASE=$URL KEY=$KEY tests/smoke_test.sh`).

## Screenshots (sẽ bổ sung sau khi deploy)

- `screenshots/dashboard.png` — dashboard deploy
- `screenshots/running.png` — service đang chạy
- `screenshots/test.png` — kết quả `curl` trên URL public
