# Benchmark & Observability Report — Day 14

**Họ tên:** Phạm Ngọc Sơn (MSSV 2A202603533, K5-L3A)
**Ngày chạy:** 23/11/2026
**Môi trường:** Windows 10 + Docker Desktop (WSL2 engine), 4 CPU / 7.7 GB RAM. Mock LLM, chạy offline. Mỗi container `agent` giới hạn 0.5 CPU / 256 MB.

> Mọi số liệu lấy từ file trong [`reports/`](reports/), [`benchmark-results/`](benchmark-results/) và [`screenshots/`](screenshots/). Develop (mục 2–3) chạy trực tiếp bằng Python trên máy; production (mục 4–5) chạy bằng Docker Compose.

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | **< 500 ms** | Latency "bình thường" của mock LLM ≈ 200 ms (p50), nên 500 ms là ~2.5× — đủ rộng cho jitter, nhưng sẽ vi phạm ngay khi tail chậm (+1.5 s) chiếm > 5 % request. |
| Error rate `/ask` | **< 2 %** | Upstream LLM có lỗi nền ~1 % (`MOCK_ERROR_RATE=0.01`); SLO 2 % chừa error budget 1 %. Alert (>5 %/1 phút) lỏng hơn SLO để tránh alert fatigue. |
| Accuracy trên golden dataset | **≥ 90 %, không regression** | 23 câu: 1 câu sai ≈ 4.3 điểm %. Quality gate chặn deploy khi có câu từng đúng nay sai. (Sau khi sửa KB, đạt 100 %.) |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2, 300 request mỗi mức)

Nguồn: `reports/load_v2_c{1,10,50,100}.json`

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 3.53 | 202.4 | 1668.4 | 1718.4 | 1.00 % | ❌ FAIL (p95) |
| 10 | 32.32 | 202.6 | 497.1 | 1722.7 | 1.00 % | ✅ PASS (sát ngưỡng) |
| 50 | 72.45 | 250.2 | 1513.0 | 2078.6 | 1.33 % | ❌ FAIL |
| 100 | 37.99 | 1108.0 | 5541.7 | 5879.3 | 0.33 % | ❌ FAIL |

**Nhận xét:**

- **RPS không tăng tuyến tính.** 1 → 10 → 50 tăng gần tuyến tính (3.5 → 32 → 72 req/s ≈ concurrency / 0.2 s) vì mỗi request chủ yếu chờ I/O (mock LLM `sleep`), nhưng ở **c=100 RPS tụt về 38** và p50 nhảy lên 1.1 s: agent (1 process Python, 1 event loop) đã **bão hoà**, request xếp hàng chờ nên latency tăng thay vì throughput tăng. Điểm tối ưu nằm quanh c≈50.
- **c=1 vi phạm SLO p95 dù không có tải** — do mẫu nhỏ: với 300 request và ~3 % request bị chậm +1.5 s, 3 % × 300 ≈ 9–10 request chậm nên p95 rơi đúng vào ranh giới (c=10 thì p95 = 497 ms, sát ngưỡng). Đây là kết quả thật của một lần chạy; không chọn lại lần chạy "đẹp". Nó cho thấy p95 rất nhạy khi tỉ lệ request chậm ≈ 5 %.
- Error rate ~1 % ở mọi mức là lỗi 503 do mock LLM chủ động (`MOCK_ERROR_RATE`), không phải do tải.

### 2.2 Tail latency (agent v2, 1000 request, concurrency 20)

Nguồn: `reports/load_v2_slow{0,0.03,0.1}.json`

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 207.1 | 234.7 | 504.0 |
| 0.03 (mặc định) | 264.5 (+28 %) | 501.7 (+114 %) | 1709.7 (+239 %) |
| 0.1 | 375.5 (+81 %) | 1711.5 (+629 %) | 1731.7 (+244 %) |

**Nhận xét:** **p95/p99 nhạy nhất.** Khi 3 % request bị chậm, avg chỉ tăng 28 % nhưng p99 tăng gấp 3.4 lần; khi 10 % bị chậm, avg vẫn "chỉ" 375 ms (trông chấp nhận được) trong khi p95 đã 1.7 s — cứ 10 người thì 1 người đợi gần 2 giây. Trung bình bị 90 % request nhanh **pha loãng** nên che mất đuôi; do đó SLO phải đặt theo **percentile (p95/p99)**, không theo average. (p99 ở mức 0 vẫn 504 ms vì còn lỗi/jitter nền.)

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`, 23 câu)

Nguồn: `reports/eval_v1.json`, `eval_v2.json`, `eval_v2_fixed.json`

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3 % (1/23) | 91.3 % (21/23) | **100 % (23/23)** |
| Avg tokens / câu | 56.3 | 108.8 | 114.6 |
| Tổng cost (USD) | 0.000394 | 0.000758 | 0.000799 |
| Cost / câu đúng (USD) | 0.000394 | 0.0000361 | 0.0000347 |
| Quality gate | ❌ FAIL | ✅ PASS (≥ 80 %, 0 regression vs v1) | ✅ PASS (`--min-accuracy 1.0`, 0 regression vs v2) |

**Những câu v2 trả lời sai ban đầu và cách sửa** (`reports/eval_v2.json`):

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` ("JWT khác gì API key…") | `token`, `hết hạn`, `chữ ký` | Thêm vào `KNOWLEDGE_BASE` (`utils/mock_llm.py`) entry với trigger `["jwt","api key"]`: JWT là token tự chứa claims, có **chữ ký** số, **hết hạn** theo `exp`; API key là chuỗi tĩnh không hết hạn. |
| `scaling-03` ("Kubernetes HPA scale dựa trên…") | `cpu`, `memory`, `custom metrics` | Thêm entry trigger `["kubernetes","hpa","autoscal"]`: HPA scale theo **CPU** và **memory**, hoặc **custom metrics**. |

Chỉ sửa knowledge base; **`golden_dataset.jsonl` và ngưỡng chấm không bị đụng**. Trigger được chọn đủ hẹp (`jwt`, `hpa`, `kubernetes` chỉ xuất hiện trong 2 câu này) nên không gây regression — kết quả: 2 câu cải thiện, **0 regression**, exit code 0. Kiểm tra gate chiều ngược: chạy v1 với `--baseline reports/eval_v2.json` → **exit code 1** (chặn merge).

**Trade-off v1 vs v2:** v2 tốn gấp ~2× token (prompt kèm context) nên cost tuyệt đối gần gấp đôi (0.000394 → 0.000758 USD/23 câu) và thêm bước retrieval ~20 ms, **nhưng accuracy từ 4.3 % lên 91.3–100 %**, nên **cost trên mỗi câu trả lời đúng giảm ~11×** (0.000394 → 0.0000361). Đổi lại chi phí/latency nhỏ để lấy chất lượng là đáng.

---

## 4. Observability stack (production)

Chạy `docker compose` (agent ×2, Nginx, Prometheus, Grafana, Jaeger, Locust), 30 user Locust giữ liên tục trong suốt các thí nghiệm. Unit test alert: `promtool test rules` → **SUCCESS** ([`reports/promtool_test.txt`](reports/promtool_test.txt)).

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải — [`screenshots/grafana-dashboard.png`](screenshots/grafana-dashboard.png) (thí nghiệm B), thêm [`baseline-grafana.png`](screenshots/baseline-grafana.png), `exp-A/B/C/D/E-grafana.png`
- [x] Trace chậm trong Jaeger — [`screenshots/jaeger-slow-trace.png`](screenshots/jaeger-slow-trace.png) (span `chat mock-llm-small` chiếm gần hết thời gian)
- [x] Trace lỗi trong Jaeger (`POST /ask` 503) — [`screenshots/jaeger-error-trace.png`](screenshots/jaeger-error-trace.png). Ảnh chỉ thể hiện các span bị đánh dấu lỗi (không mở phần event); event `exception` được xác nhận trong JSON của một trace lỗi khác (`90930174cdd781b31ec08a9ea48a120d`, chạy 26/11): [`reports/error_trace_exception.json`](reports/error_trace_exception.json)
- [x] Prometheus Alerts đang **firing** — [`screenshots/prometheus-alert-firing.png`](screenshots/prometheus-alert-firing.png); thêm `exp-A/B/C/D/E-prometheus-alerts.png`

> Ghi chú: trên máy này cổng 16686 và 3000 đã bị chương trình khác chiếm nên khi chạy Jaeger UI được map ra `:16687` và Grafana ra `:3300` (chỉ khác cổng host, không đổi file trong repo).

### 4.2 Thí nghiệm "phá hệ thống"

Thời gian đo từ lúc chạy `docker compose up -d` với cấu hình mới (hoặc `docker pause`) đến lúc `/api/v1/alerts` báo `firing`. Nguồn: [`reports/experiments.json`](reports/experiments.json).

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | pending sau 27 s → **firing sau 90.6 s** | Error rate (đỏ, 16.5 %); Requests/s theo status (xuất hiện 503) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | pending sau 24 s → **firing sau 141.7 s** | Latency p50/p95/p99 (p95/p99 vọt lên ~1.7 s) |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | pending sau 21 s → **firing sau 138.9 s** | Cost burn rate (USD/giờ) vượt đường $2 |
| D | `docker pause d14p-agent-1` | `AgentInstanceDown` | pending sau 9 s → **firing sau 39.2 s** | Instances up (2 → 1) |
| E | `AGENT_VERSION=v1` | **không có** (sau 150 s: `alerts: []`) | — | Bảng "Phiên bản đang chạy" (`v1`); Retrieval hit ratio hiện **No data** |

Ghi chú: (1) thời gian firing = thời gian chờ `for:` + cửa sổ `rate()` + chu kỳ scrape 5 s; (2) ở D, `LLMCostBurnRateHigh` của thí nghiệm C vẫn đang firing (cửa sổ `rate(...[5m])` chưa trôi hết) — thấy trong `exp-D-prometheus-alerts.png`; (3) thí nghiệm E phải chạy lại vì tiến trình điều phối bị ngắt giữa chừng — lần chạy lại dùng cùng cấu hình, tải 30 user, đợi ~3 phút, kết quả không có alert nào; tokens/s lúc đó ≈ 1 003 (ô "LLM cost (1h)" đỏ là dư âm của thí nghiệm C, không phải của v1). (4) Chạy lại E ngày 26/11 để chụp đủ dashboard ([`exp-E-grafana-retrieval.png`](screenshots/exp-E-grafana-retrieval.png), [`reports/exp_E_rerun.json`](reports/exp_E_rerun.json)): 200 s tải 30 user, không alert; v1 không phát metric `agent_retrieval_total` nên panel hit ratio trống.

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

v1 vẫn trả HTTP 200 nhanh nên các metric hạ tầng — error rate, latency, instance up — đều "xanh"; chỉ **nội dung** câu trả lời sai (accuracy 91 % → 4 %). Cách phát hiện: (1) **eval trong CI/CD** trên golden dataset với quality gate + so baseline *trước khi* deploy (đã chứng minh: v1 vs baseline v2 → exit 1); (2) **eval liên tục trên production** (canary/synthetic: chạy golden set định kỳ vào endpoint thật, export `eval_accuracy` thành metric rồi alert khi tụt); (3) metric đặc thù chất lượng như `retrieval hit ratio` — lưu ý với v1 metric này **biến mất** (panel No data) chứ không tụt, nên alert phải dùng `absent(agent_retrieval_total)` ngoài ngưỡng `ratio < x`, tỉ lệ "không biết/trả lời mặc định", feedback 👍/👎 của người dùng; (4) gắn version vào metric (`agent_info{version}`) để đối chiếu mốc thời gian đổi version với chỉ số chất lượng.

### 4.3 Debug bằng trace

Trace chậm bắt được ở lần đo riêng (gửi tới khi gặp request chậm, lấy `X-Trace-ID`), rồi tra Jaeger và grep log:

- `trace_id`: `125bee9a80c8589cd253d766e28f903d`
- Tổng thời gian: **1703.8 ms** (`POST /ask`)
- Span chiếm nhiều thời gian nhất: **`chat mock-llm-small` (1678.1 ms, ~98.5 %)**; `agent.retrieve_context` chỉ 23.2 ms, `agent.run` 1701.4 ms → nút thắt là **upstream LLM**, không phải code của agent.
- Dòng log tương ứng (`grep trace_id`, [`reports/slow_trace_log.json`](reports/slow_trace_log.json)):

```json
{"ts": "2026-11-23T08:51:31.333504+00:00", "level": "INFO", "service": "observable-agent", "instance": "a42336f81947", "event": "llm_call", "trace_id": "125bee9a80c8589cd253d766e28f903d", "span_id": "f95eac3c32c07a41", "request_id": "99ab1fb51c3d", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 78, "output_tokens": 46, "cost_usd": 3.9e-05, "llm_ms": 1676.6}
{"ts": "2026-11-23T08:51:31.333920+00:00", "level": "INFO", "service": "observable-agent", "instance": "a42336f81947", "event": "http_request", "trace_id": "125bee9a80c8589cd253d766e28f903d", "span_id": "f95eac3c32c07a41", "request_id": "99ab1fb51c3d", "method": "POST", "route": "/ask", "status": 200, "ms": 1703.1}
```

(Trace chậm 1757 ms được chụp trong thí nghiệm B: `0dd48ccc745c2a8220803edbb16d3cf0`, ảnh `jaeger-slow-trace.png`; trace lỗi: `e03eb4865e681b9f47dd9fed40a1da22`, ảnh `jaeger-error-trace.png`.)

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Nguồn: `benchmark-results/scale_1_stats.csv`, `scale_3_stats.csv` (dòng `/ask`).

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 58.0 | 200 | 270 | 1700 | 65 / 7 100 (0.92 %) |
| 3 | 57.5 | 200 | 350 | 1700 | 60 / 7 105 (0.84 %) |

(Toàn bộ endpoint gồm `/health`: 64.4 → 63.2 req/s.)

**Giải thích kết quả:** **Scale từ 1 lên 3 instance không cải thiện gì** — RPS gần như y hệt (58.0 vs 57.5), p95 thậm chí nhỉnh hơn (270 → 350 ms, trong ngưỡng nhiễu), p99 giữ nguyên 1700 ms. Lý do:

1. **Nút thắt là bộ sinh tải, không phải agent.** Locust dùng mô hình *closed loop* với `wait_time = between(0.5, 2)`: 100 user, mỗi user chờ trung bình ~1.25 s + ~0.2 s xử lý → trần lý thuyết ≈ 100 / 1.45 ≈ 69 req/s. Ở 58–64 req/s agent đơn lẻ **chưa bão hoà** (p50 vẫn 200 ms, p95 270 ms) nên thêm instance chỉ có thêm công suất nhàn rỗi. Muốn thấy scale có lợi phải tăng tải (nhiều user hơn / bỏ `wait_time`), như thí nghiệm develop c=100 cho thấy 1 process bão hoà khi RPS ≳ 70 với concurrency cao.
2. **p99 ≈ 1.7 s là đuôi do upstream LLM** (`MOCK_SLOW_RATE` 3 % cộng +1.5 s) — scale ngang **không** rút ngắn một lời gọi LLM chậm, chỉ giúp thêm công suất song song.
3. 3 container cùng chia sẻ 4 CPU của Docker Desktop (mỗi cái giới hạn 0.5 CPU) cùng Nginx/Prometheus/Grafana/Jaeger/Locust nên có thể tranh chấp tài nguyên, giải thích phần nào p95 nhích lên.
4. Failures ~0.8–0.9 % ≈ đúng `MOCK_ERROR_RATE=0.01` (503 do mock LLM), không đổi theo số instance.

---

## 6. Kết luận

- 3 điều học được về benchmark & observability:
  1. **Percentile, không phải average.** Tăng `MOCK_SLOW_RATE` từ 0 lên 0.1 làm avg +81 % nhưng p95 +629 %; SLO phải theo p95/p99, và p95 từ 300 mẫu rất nhiễu (chạy c=1 fail còn c=10 pass) nên cần đủ mẫu / đo lặp.
  2. **Metric hạ tầng xanh ≠ agent đúng.** Thí nghiệm E (v1) không alert nào, chỉ eval trên golden dataset bắt được (4.3 % vs 91–100 %); eval phải nằm trong CI **và** chạy định kỳ trên production.
  3. **Scale ngang không chữa được mọi thứ.** Phải xác định nút thắt trước (bộ sinh tải, upstream LLM, hay agent): thêm instance không giảm p99 vì đuôi nằm ở LLM, và benchmark sai mô hình tải sẽ cho kết luận sai. Trace → log (`trace_id`) rút ngắn việc tìm nguyên nhân từ "chậm" thành "span `chat` chiếm 98.5 %".
- Nếu đưa lên production thật, sẽ thêm: **metric/alert từ tầng Nginx/LB hoặc synthetic check bên ngoài** (vì lỗi sinh ra ở LB, ví dụ 502/504 khi một instance treo, không đi qua metric của agent; bài này chưa đo số lỗi đó), **eval accuracy định kỳ** + alert khi tụt, **cost theo user/ngày** và alert gần hết budget tháng, **saturation** (in-flight, CPU/memory container), **tỉ lệ 429/402** để biết khi nào người dùng chạm limit, và **error budget burn rate** (multi-window) thay cho ngưỡng cố định.
