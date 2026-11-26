# Deployment Information

> **TRẠNG THÁI (26/11/2026): đã deploy, secret và `ENVIRONMENT` đã đúng; Redis CHƯA được kết nối.** Còn lại: xem mục "Việc cần làm".

## Public URL

https://k5-l3a-day14-phamngocson-2a202603533.onrender.com

## Platform

Render — Web Service, Docker, gói Free, repo `main` (commit đang chạy: `aaa4dd9`).

## Kết quả kiểm tra hiện tại (sau khi đặt biến môi trường)

Log: [`reports/render_state_probe.txt`](reports/render_state_probe.txt). Lần kiểm tra đầu (chưa đặt biến, app nhận key mặc định): [`reports/render_smoke_test_before_fix.txt`](reports/render_smoke_test_before_fix.txt).

| Kiểm tra | Kết quả | Đạt? |
|---|---|---|
| `GET /`, `GET /ready` | `200`, `environment=production` | ✅ |
| `GET /docs` | `404` | ✅ |
| `POST /ask` không key | `401` | ✅ |
| Key mặc định / key mới | `401` / `200` | ✅ |
| 25 request song song, cùng user (giới hạn 10/phút) | **16** và **19** request `200` ở hai lần đo | ❌ state chưa dùng chung (chưa dùng Redis) |

Cùng phép thử với image mới + Valkey 8.1 ở local: đúng **10** request `200` ([`reports/valkey81_test.txt`](reports/valkey81_test.txt)).

## Việc cần làm (theo đúng thứ tự)

1. ~~Tạo Redis~~ — đã tạo Render Key Value (Free, Oregon, Valkey 8.1).
2. ~~Đặt `ENVIRONMENT`, `AGENT_API_KEY`, `JWT_SECRET`, ...~~ — đã đặt.
3. **Đặt `REDIS_URL`:** trang Key Value → **Connect** → copy **Internal URL** (`redis://...`) → web service → **Environment** → `REDIS_URL` → lưu và deploy. Web service phải cùng region (Oregon).
4. **Commit và push** bản sửa. Từ bản này, trên Render/Railway app **từ chối khởi động** nếu thiếu `AGENT_API_KEY`, `JWT_SECRET` hoặc `REDIS_URL` — vì vậy làm bước 3 trước.
5. **Kiểm tra lại** (phải đạt hết; `KEY` lấy từ `.env.render`, file này bị gitignore):

```bash
export URL=https://k5-l3a-day14-phamngocson-2a202603533.onrender.com
export KEY=<AGENT_API_KEY>
curl $URL/ready                      # ... "storage":"redis"
BASE=$URL KEY=$KEY bash tests/smoke_test.sh | tee reports/render_smoke_test.txt
```

6. Chụp lại `screenshots/running.png` (phải thấy `"environment":"production"`) và chụp `screenshots/test.png` (kết quả lệnh trên, che key).

## Render Blueprint (tuỳ chọn)

[`render.yaml`](render.yaml) khai báo sẵn web service + Redis và tự sinh secret. Dùng **New → Blueprint** sẽ tạo **service mới với URL khác**; service hiện tại tạo thủ công nên không đọc file này.

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png) — chụp lần deploy đầu
- [Environment variables](screenshots/environment.png) — giá trị đã được Render che
- [Redis (Key Value)](screenshots/redis-keyvalue.png)
- [Service running](screenshots/running.png) — chụp **trước khi sửa** (còn `development`), cần chụp lại
- `screenshots/test.png` — chưa có, chụp sau bước 5
