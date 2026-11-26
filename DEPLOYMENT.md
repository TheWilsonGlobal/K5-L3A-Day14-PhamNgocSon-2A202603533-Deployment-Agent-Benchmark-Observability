# Deployment Information

> **TRẠNG THÁI (26/11/2026): đã deploy và kiểm tra đạt.** Commit `1a00bcd`, storage Redis.

## Public URL

https://k5-l3a-day14-phamngocson-2a202603533.onrender.com

> Gói Free: service ngủ khi không có traffic, request đầu có thể chậm 50 giây trở lên. Gọi `/health` trước khi kiểm tra.

## Platform

- Render **Web Service** (Docker, Free), branch `main`.
- Render **Key Value** (Free, Oregon, Valkey 8.1, `allkeys-lru`, không persistence).

## Environment Variables Set

| Biến | Giá trị | Ghi chú |
|---|---|---|
| `PORT` | Render inject | |
| `ENVIRONMENT` | `production` | tắt `/docs` |
| `REDIS_URL` | Internal URL của Key Value | state: rate limit, cost, history |
| `AGENT_API_KEY` | chuỗi ngẫu nhiên | không ghi vào repo |
| `JWT_SECRET` | chuỗi ngẫu nhiên | không ghi vào repo |
| `RATE_LIMIT_PER_MINUTE` | `10` | |
| `MONTHLY_BUDGET_USD` | `10.0` | |
| `LOG_LEVEL` | `INFO` | |

Trên Render/Railway, app **không khởi động** nếu thiếu `AGENT_API_KEY`, `JWT_SECRET` hoặc `REDIS_URL`.

## Test Commands

```bash
export URL=https://k5-l3a-day14-phamngocson-2a202603533.onrender.com
export KEY=<AGENT_API_KEY>

curl $URL/health                      # 200 {"status":"ok",...}
curl $URL/ready                       # 200 {"ready":true,...,"storage":"redis"}

curl -s -o /dev/null -w "%{http_code}\n" -X POST $URL/ask \
  -H "Content-Type: application/json" -d '{"user_id":"test","question":"Hello"}'      # 401

curl -X POST $URL/ask -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"user_id":"test","question":"Hello"}'                                          # 200

BASE=$URL KEY=$KEY bash tests/smoke_test.sh      # 401 / 200 / 9 x 200 rồi 429
```

## Kết quả kiểm tra (26/11/2026, 12:40 UTC)

| Kiểm tra | Kết quả |
|---|---|
| `/health`, `/ready` | `200`, `storage=redis` |
| `/ask` không key / sai key / đúng key | `401` / `401` / `200` |
| Rate limit | 10 request `200` rồi `429`; user khác không bị ảnh hưởng |
| 25 request song song, cùng user (2 lần) | đúng **10** `200`, 15 `429` |
| History đọc lặp lại / song song | luôn cùng một giá trị |
| `environment`, `/docs` | `production`, `404` |
| Key mặc định | `401` |

Cost guard (`402`) không thử trên cloud vì phải hạ budget của service; đã kiểm chứng ở local ([`reports/lab06_cost_guard_test.txt`](reports/lab06_cost_guard_test.txt)).

Log: [`reports/render_smoke_test.txt`](reports/render_smoke_test.txt), [`reports/render_state_probe_after_redis.txt`](reports/render_state_probe_after_redis.txt).

### Sự cố ở lần deploy đầu (đã sửa)

Chưa đặt biến môi trường nên app chạy `development`, nhận API key mặc định và không dùng Redis ([`reports/render_smoke_test_before_fix.txt`](reports/render_smoke_test_before_fix.txt), [`reports/render_state_probe.txt`](reports/render_state_probe.txt)). Đã đặt biến, tạo Key Value, và sửa code để thiếu cấu hình thì không khởi động.

## Render Blueprint (tuỳ chọn)

[`render.yaml`](render.yaml) khai báo web service + Redis (cùng region Oregon) và tự sinh secret. Dùng **New → Blueprint** sẽ tạo service mới với URL khác; service hiện tại tạo thủ công. Chưa deploy thử bằng Blueprint.

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png) — lần deploy đầu
- [Service running](screenshots/running.png) (`production`) và [`/ready`](screenshots/running-ready.png) (`storage: redis`)
- [Test results](screenshots/test.png) — dựng từ log thật, không phải ảnh chụp terminal
- [Environment variables](screenshots/environment.png) (giá trị được Render che)
- [Redis (Key Value)](screenshots/redis-keyvalue.png)
