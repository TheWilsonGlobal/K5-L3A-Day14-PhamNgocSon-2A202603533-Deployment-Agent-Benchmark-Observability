#!/usr/bin/env bash
# Kiểm chứng Part 4-5: auth, rate limit, health/ready, stateless.  Usage: BASE=http://localhost KEY=... ./tests/smoke_test.sh
BASE=${BASE:-http://localhost}; KEY=${KEY:?set KEY}
H='Content-Type: application/json'
echo "== /health";  curl -s -w "  [%{http_code}]\n" $BASE/health
echo "== /ready";   curl -s -w "  [%{http_code}]\n" $BASE/ready
echo "== POST /ask không có key (mong đợi 401)"
curl -s -w "  [%{http_code}]\n" -X POST $BASE/ask -H "$H" -d '{"user_id":"alice","question":"Hello"}'
echo "== POST /ask sai key (mong đợi 401)"
curl -s -w "  [%{http_code}]\n" -X POST $BASE/ask -H "$H" -H "X-API-Key: wrong" -d '{"user_id":"alice","question":"Hello"}'
echo "== POST /ask đúng key (mong đợi 200)"
curl -s -w "  [%{http_code}]\n" -X POST $BASE/ask -H "$H" -H "X-API-Key: $KEY" -d '{"user_id":"alice","question":"What is Docker?"}'
echo "== Rate limit: 14 request nữa của alice (đã dùng 1/10) -> mong đợi 9x200 rồi 429"
for i in $(seq 1 14); do
  printf "req %02d -> " $i
  curl -s -o /dev/null -w "%{http_code}\n" -X POST $BASE/ask -H "$H" -H "X-API-Key: $KEY" -d '{"user_id":"alice","question":"test"}'
done
echo "== user khác (bob) không bị ảnh hưởng (mong đợi 200)"
curl -s -o /dev/null -w "[%{http_code}]\n" -X POST $BASE/ask -H "$H" -H "X-API-Key: $KEY" -d '{"user_id":"bob","question":"hi"}'
