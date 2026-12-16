package main

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strconv"
	"sync"
	"time"
)

type rateBucket struct {
	tokens     float64
	lastRefill time.Time
}

type RateLimiter struct {
	mu       sync.Mutex
	buckets  map[string]*rateBucket
	capacity float64
	ratePerS float64
}

func NewRateLimiter(capacity, ratePerSec float64) *RateLimiter {
	return &RateLimiter{
		buckets:  make(map[string]*rateBucket),
		capacity: capacity,
		ratePerS: ratePerSec,
	}
}

func (rl *RateLimiter) Allow(key string) bool {
	rl.mu.Lock()
	defer rl.mu.Unlock()

	now := time.Now()
	b, ok := rl.buckets[key]
	if !ok {
		rl.buckets[key] = &rateBucket{tokens: rl.capacity - 1, lastRefill: now}
		return true
	}

	elapsed := now.Sub(b.lastRefill).Seconds()
	b.tokens += elapsed * rl.ratePerS
	if b.tokens > rl.capacity {
		b.tokens = rl.capacity
	}
	b.lastRefill = now

	if b.tokens < 1 {
		return false
	}
	b.tokens--
	return true
}

func newRequestID() string {
	buf := make([]byte, 8)
	if _, err := rand.Read(buf); err != nil {
		return strconv.FormatInt(time.Now().UnixNano(), 16)
	}
	return "gw-" + hex.EncodeToString(buf)
}

func clientIP(r *http.Request) string {
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return r.RemoteAddr
	}
	return host
}

func NewGatewayHandler(upstream *url.URL, limiter *RateLimiter) http.Handler {
	proxy := httputil.NewSingleHostReverseProxy(upstream)
	mux := http.NewServeMux()

	mux.HandleFunc("/gateway/health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"status":   "ok",
			"service":  "agentops-edge-gateway-go",
			"upstream": upstream.String(),
		})
	})

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		ip := clientIP(r)
		if !limiter.Allow(ip) {
			w.Header().Set("Content-Type", "application/problem+json")
			w.WriteHeader(http.StatusTooManyRequests)
			_ = json.NewEncoder(w).Encode(map[string]any{
				"title":  "Too Many Requests",
				"status": http.StatusTooManyRequests,
				"detail": "Edge gateway rate limit exceeded.",
			})
			return
		}

		reqID := newRequestID()
		start := time.Now()
		r.Header.Set("X-Gateway-Request-Id", reqID)
		w.Header().Set("X-Gateway-Request-Id", reqID)
		proxy.ServeHTTP(w, r)
		w.Header().Set("X-Gateway-Latency-Ms", strconv.FormatFloat(float64(time.Since(start).Microseconds())/1000.0, 'f', 2, 64))
	})

	return mux
}

func main() {
	upstreamRaw := os.Getenv("AGENTOPS_UPSTREAM_URL")
	if upstreamRaw == "" {
		upstreamRaw = "http://127.0.0.1:8010"
	}
	upstream, err := url.Parse(upstreamRaw)
	if err != nil {
		log.Fatalf("invalid AGENTOPS_UPSTREAM_URL: %v", err)
	}

	listenAddr := os.Getenv("AGENTOPS_GATEWAY_ADDR")
	if listenAddr == "" {
		listenAddr = "127.0.0.1:8080"
	}

	limiter := NewRateLimiter(60, 20)
	log.Printf("AgentOps Go Edge Gateway listening on %s -> %s", listenAddr, upstream.String())
	if err := http.ListenAndServe(listenAddr, NewGatewayHandler(upstream, limiter)); err != nil {
		log.Fatal(err)
	}
}
