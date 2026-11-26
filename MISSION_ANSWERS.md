# Day 14 Lab — Mission Answers

> **Học viên:** Phạm Ngọc Sơn · **MSSV:** 2A202603533 · **Lớp:** K5-L3A
> Mọi số liệu dưới đây là output chạy thật: trên máy local (Docker Desktop, WSL2, 4 CPU / 7.7 GB RAM) và trên Render (Part 3). Log gốc nằm trong [`reports/`](reports/).

---

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found (`01-localhost-vs-production/develop/app.py`)

1. **API key / DB password hardcode trong code** (`OPENAI_API_KEY = "sk-..."`, `DATABASE_URL = "postgresql://admin:password123@..."`) → push lên GitHub là lộ secret.
2. **Không có config management**: `DEBUG = True`, `MAX_TOKENS = 500` viết cứng, không đọc từ biến môi trường nên dev/staging/prod phải sửa code.
3. **Dùng `print()` thay vì logging có cấu trúc**, và còn **in cả secret** (`print(f"[DEBUG] Using key: {OPENAI_API_KEY}")`) ra stdout/log aggregator.
4. **Không có health check** (`/health`, `/ready`) → platform không biết khi nào agent crash để restart, load balancer không biết khi nào được route traffic.
5. **Port và host cứng** (`host="localhost"`, `port=8000`): trong container `localhost` không nhận kết nối từ ngoài, còn Railway/Render inject `PORT` qua env var.
6. **`reload=True` ở production**: file watcher tốn tài nguyên, restart bất ngờ khi file đổi.
7. **Không có graceful shutdown** và **không có xác thực / rate limit / validate input** (`question: str` nhận từ query string, ai cũng gọi được, gọi vô hạn).

### Exercise 1.2: Chạy basic version

Chạy thật `01-localhost-vs-production/develop` bằng `uvicorn app:app --port 18001` (cổng 8000 trên máy đang bị chương trình khác chiếm nên không dùng `python app.py`). `POST /ask?question=Hello` → `200`, `GET /health` → `404`, và stdout in ra API key hardcode ([`reports/ex1_develop_test.txt`](reports/ex1_develop_test.txt)). Agent chạy được nhưng **chưa production-ready** vì các mục ở 1.1.

### Exercise 1.3: Comparison table

| Feature | Develop (basic) | Production (advanced) | Tại sao quan trọng? |
|---|---|---|---|
| **Config** | Hardcode trong code (`DEBUG=True`, key, DB URL) | `config.py` đọc toàn bộ từ env var (12-factor); `validate()` chặn secret mặc định (bản Lab 06 còn bắt buộc `REDIS_URL` và kiểm tra cả khi chạy trên Render/Railway) | Cùng 1 image chạy ở dev/staging/prod; secret không nằm trong git |
| **Health check** | Không có | `GET /health` (liveness) + `GET /ready` (readiness) | Platform tự restart khi chết, LB chỉ route khi sẵn sàng |
| **Logging** | `print()` kèm secret | JSON log có field cố định, không log secret | Parse/search được ở Loki/Datadog, không rò rỉ |
| **Shutdown** | Tắt đột ngột, mất request đang xử lý | `lifespan` + xử lý `SIGTERM`, đặt `is_ready=False`, chờ request in-flight | Deploy/scale không làm rớt request của người dùng |
| **Host / Port** | `localhost:8000` cứng | `0.0.0.0` + `PORT` từ env | Container và PaaS (Railway/Render) bắt buộc |
| **Secrets** | Hardcode, bị in ra log | Env var / secret manager, `.env` trong `.gitignore` | Lộ key = mất tiền + mất dữ liệu |
| **Debug reload** | `reload=True` | `reload` chỉ khi `DEBUG=true` | Tránh restart ngoài ý muốn |

---

## Part 2: Docker

### Exercise 2.1: Dockerfile questions (`02-docker/develop/Dockerfile`)

1. **Base image:** `python:3.11` (bản đầy đủ, ~1 GB, kèm gcc, compiler…).
2. **Working directory:** `/app`.
3. **Vì sao `COPY requirements.txt` trước:** tận dụng **layer cache**. Chỉ khi `requirements.txt` đổi thì bước `pip install` (chậm) mới chạy lại; sửa code `app.py` không làm cài lại dependency.
4. **CMD vs ENTRYPOINT:** `CMD` là lệnh/tham số **mặc định**, bị ghi đè dễ dàng bằng `docker run image <lệnh khác>`. `ENTRYPOINT` là executable **cố định** của container, tham số truyền vào `docker run` chỉ được **nối thêm** (muốn thay phải dùng `--entrypoint`). Hai cái hay dùng chung: `ENTRYPOINT ["uvicorn"]` + `CMD ["app:app"]`.

### Exercise 2.2: Build và run

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
```
Build thành công. Chạy container `docker run -p 18002:8000 my-agent:develop`: `GET /health` → `200 {"status":"ok",...,"container":true}`, `POST /ask?question=What%20is%20Docker` → `200` ([`reports/ex2_develop_container_test.txt`](reports/ex2_develop_container_test.txt)).

### Exercise 2.3: Multi-stage build (`02-docker/production/Dockerfile`)

- **Stage 1 (`builder`)**: `python:3.11-slim` + `gcc`, `libpq-dev`, chạy `pip install` để biên dịch/cài dependency.
- **Stage 2 (`runtime`)**: `python:3.11-slim` sạch, chỉ `COPY --from=builder` phần site-packages đã cài + code; tạo user **non-root** (`appuser`), có `HEALTHCHECK`.
- **Vì sao nhỏ hơn:** compiler, header, apt cache, pip cache của stage builder **không vào image cuối**; base image là `slim` thay vì bản đầy đủ.

Kết quả đo bằng `docker images` / `docker image inspect` (output ở [`reports/docker_images.txt`](reports/docker_images.txt)):

| Image | Size |
|---|---|
| `my-agent:develop` (`python:3.11`, single-stage) | **1 668 MB** (1 667 964 649 B) |
| `my-agent:advanced` (multi-stage, slim, non-root) | **240 MB** (240 229 360 B) |
| **Lab 06 `06-lab-complete-agent`** (bài nộp) | **250 MB** (249 675 444 B) — **< 500 MB ✅** |

- **Develop: 1 668 MB · Production: 240 MB · Chênh lệch: −85.6 %** (giảm hơn mức 50–70 % trong đề vì base `python:3.11` đầy đủ rất nặng).

### Exercise 2.4: Docker Compose stack

Stack của Lab 06 ([`docker-compose.yml`](docker-compose.yml)):

```
 Client ──▶ Nginx :80 ──▶ agent (1..N replicas, :8000) ──▶ Redis :6379
              (LB, round-robin qua Docker DNS)               (rate limit, cost, history)
```

3 service: `nginx` (chỉ cổng 80 ra ngoài), `agent` (không publish port, scale được bằng `--scale agent=3`), `redis` (healthcheck `redis-cli ping`, `agent` chờ `service_healthy`). Giao tiếp qua network mặc định của Compose, dùng DNS tên service (`agent`, `redis`). Test:

```
$ curl localhost/health
{"status":"ok","version":"1.0.0","instance":"d0254e098872","uptime_seconds":23.2,...}  [200]
$ curl localhost/ready
{"ready":true,"instance":"d0254e098872","in_flight":1}  [200]
```
Log đầy đủ: [`reports/lab06_smoke_test.txt`](reports/lab06_smoke_test.txt).

> **Lỗi thật đã gặp và sửa:** `Dockerfile` gốc dùng `pip install --user` rồi copy `/root/.local` sang `/home/agent/.local`, nhưng user `agent` có `HOME=/app` nên Python không thấy package → container crash-loop `ModuleNotFoundError: No module named 'uvicorn'`. Đã đổi sang `pip install --prefix=/install` và `COPY --from=builder /install /usr/local` (áp dụng cho cả Lab 06 và `07/production/Dockerfile`).

---

## Part 3: Cloud Deployment

### Exercise 3.1: Render deployment

- **URL:** https://k5-l3a-day14-phamngocson-2a202603533.onrender.com
- **Platform:** Render, Web Service (Docker, Free) từ repo GitHub, branch `main`, commit `aaa4dd9`.
- **Screenshot:** [`screenshots/dashboard.png`](screenshots/dashboard.png) (deploy thành công), [`screenshots/running.png`](screenshots/running.png) (service trả JSON).
- **Kiểm tra từ máy local (26/11/2026):** `/health` `200`, `/ready` `200`, `/ask` không key / sai key `401`, có key `200`, request thứ 11 của cùng user trở đi `429` ([`reports/render_smoke_test_before_fix.txt`](reports/render_smoke_test_before_fix.txt)).
- **Lỗi cấu hình ở lần deploy đầu (đã sửa một phần):** chưa đặt biến môi trường nên app chạy `development`, `/docs` mở và nhận API key mặc định. Sau khi đặt biến: `production`, `/docs` `404`, key mặc định `401`, key mới `200`.
- **⚠️ Còn lại:** Redis (Render Key Value) đã tạo nhưng app chưa dùng: 25 request song song của một user có 16–19 request `200` thay vì tối đa 10 ([`reports/render_state_probe.txt`](reports/render_state_probe.txt)). Cần đặt `REDIS_URL` rồi test lại (xem [`DEPLOYMENT.md`](DEPLOYMENT.md)); phần này **chưa đạt** cho tới lúc đó.

---

## Part 4: API Security

Toàn bộ test chạy trên Lab 06 qua Nginx (`http://localhost`), log: [`reports/lab06_smoke_test.txt`](reports/lab06_smoke_test.txt), [`reports/lab06_cost_guard_test.txt`](reports/lab06_cost_guard_test.txt).

### Exercise 4.1: API Key authentication

- **Check ở đâu:** dependency `verify_api_key` ([`app/auth.py`](app/auth.py)) đọc header `X-API-Key`, so với `AGENT_API_KEY` (env) bằng `hmac.compare_digest` (chống timing attack).
- **Sai key:** `401 Unauthorized`. **Rotate key:** đổi env var `AGENT_API_KEY` rồi redeploy (không đổi code); muốn rotate không downtime thì cho phép nhận 2 key trong giai đoạn chuyển tiếp.

```
== POST /ask không có key  -> {"detail":"Invalid or missing API key. Include header: X-API-Key: <key>"}  [401]
== POST /ask sai key       -> {"detail":"Invalid or missing API key. ..."}  [401]
== POST /ask đúng key      -> {"user_id":"alice","answer":"Container là cách đóng gói app ...","turn":1,
                               "cost_usd":1.89e-05,"rate_limit_remaining":9,...}  [200]
```

### Exercise 4.2: JWT (đọc `04-api-gateway/production/auth.py`)

Flow: `POST /auth/token` (username/password) → server ký JWT HS256 chứa `sub`, `role`, `iat`, `exp` (60 phút) → client gửi `Authorization: Bearer <token>` → server verify chữ ký + hạn, **không cần tra DB mỗi request**. Khác API key: token **tự hết hạn**, mang **claims** (role) và **không thể sửa** nếu không có secret.

Chạy thật `04-api-gateway/production` ([`reports/ex4_jwt_test.txt`](reports/ex4_jwt_test.txt)):

```
không token                -> 401
đăng nhập student          -> token (claims sub=student, role=user, exp = iat + 3600)
token hợp lệ               -> 200
token bị sửa               -> 403 Invalid token
student gọi /admin/stats   -> 403 Admin only
rate limit student         -> tổng 10 request 200, sau đó 429
```

(Bài nộp Lab 06 dùng API key theo yêu cầu đề.)

### Exercise 4.3: Rate limiting

- **Algorithm:** *Sliding window* (bản mẫu `04/production/rate_limiter.py` dùng deque in-memory; bản nộp dùng **Redis sorted set** `ZADD`/`ZREMRANGEBYSCORE`/`ZCARD`, [`app/rate_limiter.py`](app/rate_limiter.py)) nên giới hạn dùng chung cho mọi instance.
- **Limit:** **10 request/phút/user** (`RATE_LIMIT_PER_MINUTE=10`). Bản mẫu cho admin 100 req/phút bằng cách chọn limiter theo `role`.
- **Bypass cho admin:** chọn limiter/ngưỡng khác theo role trong JWT (không bỏ hẳn limit).

Test thực tế (user `alice`, đã dùng 1 request trước đó, gửi tiếp 14 request):

```
req 01..09 -> 200
req 10..14 -> 429          # đúng request thứ 10 trong phút → bị chặn
user bob (khác) -> 200     # limit tính theo user_id, không ảnh hưởng người khác
```

### Exercise 4.4: Cost guard implementation

Cách làm ([`app/cost_guard.py`](app/cost_guard.py)):

- Mỗi user có **budget $10/tháng** (`MONTHLY_BUDGET_USD`). Chi phí lưu trong **Redis** ở key `cost:{user_id}:{YYYY-MM}` → key **đổi theo tháng nên tự reset đầu tháng** (key cũ hết hạn sau 40 ngày bằng `EXPIRE`).
- **Chặn trước, ghi sau:** `check_budget()` chạy *trước* khi gọi LLM; nếu `spent >= budget` trả **`402 Payment Required`**. Sau khi LLM trả lời, `record_cost()` cộng chi phí thực (token in/out × đơn giá) bằng `INCRBYFLOAT` (**atomic**, đúng khi nhiều instance cùng ghi).
- Thứ tự guard trong `/ask`: auth (401) → rate limit (429) → cost guard (402) → LLM.

Test với `MONTHLY_BUDGET_USD=0.00005` (mỗi request ≈ $0.0000189):

```
req 1 -> 200  (month_spent 1.89e-05)
req 2 -> 200  (month_spent 3.78e-05)
req 3 -> 200  (month_spent 5.67e-05)
req 4 -> {"detail":{"error":"Monthly budget exhausted","used_usd":5.7e-05,"budget_usd":5e-05,
          "resets":"first day of next month (UTC)"}}  [402]
user dave (khác) -> 200
$ redis-cli get cost:carol:2026-11  ->  0.0000567
```
(Sau test đã trả `MONTHLY_BUDGET_USD` về `10.0`.)

---

## Part 5: Scaling & Reliability

### Exercise 5.1: Health checks

- `GET /health` — **liveness**: process còn sống → `200 {"status":"ok",...}`. Cố ý **không phụ thuộc Redis** để Redis chập chờn không làm platform restart oan agent.
- `GET /ready` — **readiness**: `200` khi đã khởi động xong **và** `PING` Redis OK; ngược lại `503` → LB ngừng route nhưng **không restart**.
- Docker `HEALTHCHECK` / Compose healthcheck gọi các endpoint này.

### Exercise 5.2: Graceful shutdown

`uvicorn --timeout-graceful-shutdown 30`: khi nhận **SIGTERM** (Docker `stop`), uvicorn ngừng nhận kết nối mới, **chờ request in-flight xong (tối đa 30 s)**, rồi chạy phần teardown của `lifespan` (log `shutdown`, đặt `ready=false`). Compose đặt `stop_grace_period: 35s` > 30 s để Docker không SIGKILL sớm. Dockerfile dùng dạng exec (`CMD ["uvicorn", ...]`) nên uvicorn là PID 1 và nhận được tín hiệu.

Test: bắn 8 request song song rồi `docker compose stop agent` (SIGTERM) — [`reports/lab06_graceful_shutdown_test.txt`](reports/lab06_graceful_shutdown_test.txt):

```
in-flight req 1..8 -> 200          # cả 8 request đều hoàn tất
exit code container: 0             # thoát sạch, không bị SIGKILL (137)
{"event": "shutdown", "in_flight_remaining": 0, "uptime_s": 10.9}
INFO: Waiting for application shutdown. / Application shutdown complete. / Finished server process
```

> Lưu ý: bản gốc của starter đăng ký `signal.signal(SIGTERM, ...)` chỉ để log — việc đó có thể **đè** handler của uvicorn và làm shutdown không còn graceful, nên đã bỏ.

### Exercise 5.3: Stateless design

Mọi state chuyển ra Redis, instance không giữ gì trong memory:

| State | Anti-pattern (memory) | Bản nộp (Redis) |
|---|---|---|
| Conversation history | `dict` toàn cục | list `hist:{user_id}` (`RPUSH`+`LTRIM` 20 tin, TTL 1h) |
| Rate limit | deque trong process | sorted set `rl:{user_id}` |
| Cost / budget | biến toàn cục `_daily_cost` | `cost:{user_id}:{YYYY-MM}` (`INCRBYFLOAT`) |

### Exercise 5.4: Load balancing

`docker compose up -d --scale agent=3` → 3 replica `agent` sau Nginx (Docker DNS round-robin, `proxy_next_upstream` retry sang instance khác khi lỗi). Header `X-Served-By` / field `served_by` cho thấy request đi qua các instance khác nhau.

### Exercise 5.5: Test stateless ([`tests/test_stateless.py`](tests/test_stateless.py))

Log: [`reports/lab06_stateless_test.txt`](reports/lab06_stateless_test.txt)

```
turn 1 served_by=7b89929f58e9
turn 2 served_by=d0254e098872
turn 3 served_by=993ee168757f          # 3 instance khác nhau phục vụ cùng 1 conversation
...
instances used: ['7b89929f58e9', '993ee168757f', 'd0254e098872']
killing container d0254e098872          # kill 1 instance giữa chừng
after kill: turn 7 / 8 / 9 served_by=7b89929f58e9      # request vẫn thành công
history messages: 18 (mong đợi 18 = 9 lượt x 2)
✅ STATELESS OK: conversation còn nguyên sau khi kill 1 instance
```

---

## Part 6/7 — xem thêm

- Kiểm tra production readiness: `python check_production_ready.py` → **20/20 checks passed (100%)**.
- Fail-closed config (thiếu secret/Redis trên cloud thì app không khởi động): [`reports/config_failclosed_test.txt`](reports/config_failclosed_test.txt), 8/8 PASS.
- Stack ở root repo (3 agent) chạy lại smoke test + stateless sau khi sửa: [`reports/root_stack_test.txt`](reports/root_stack_test.txt).
- Benchmark & observability: [`BENCHMARK_REPORT.md`](BENCHMARK_REPORT.md).
