package main

import (
	"encoding/json"
	"io"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
)

type meetMediaObject struct {
	URL, User, School, Method string
	Size                      int64
}

func (a *app) meetMediaLink(w http.ResponseWriter, r *http.Request, target, method string, ttl time.Duration, size int64) (string, bool) {
	job, recorder := r.Context().Value(recordingJobKey{}).(recordingWorkerJob)
	if os.Getenv("MEET_CENTRAL_URL") == "" || (recorder && (job.Node != "" || job.Mode == "cloudflare")) {
		return target, true
	}
	u := who(r)
	grant, err := json.Marshal(meetMediaObject{URL: target, User: u.ID, School: u.School, Method: method, Size: size})
	if err != nil {
		problem(w, 503, "Chưa mở được tệp. Vui lòng thử lại.")
		return "", false
	}
	token := uid()
	if err := a.cache.Set(r.Context(), "meet-media:"+token, grant, ttl).Err(); err != nil {
		problem(w, 503, "Chưa mở được tệp. Vui lòng thử lại.")
		return "", false
	}
	w.Header().Set("Cache-Control", "private, no-store")
	return "/api/media-object/" + token, true
}

func (a *app) meetMediaTransfer(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "private, no-store")
	token := r.PathValue("token")
	u := who(r)
	raw, err := a.cache.Get(r.Context(), "meet-media:"+token).Bytes()
	var grant meetMediaObject
	if len(token) != 32 || err != nil || json.Unmarshal(raw, &grant) != nil ||
		grant.User != u.ID || grant.School != u.School ||
		(r.Method != grant.Method && !(r.Method == "HEAD" && grant.Method == "GET")) {
		problem(w, 404, "Liên kết đã hết hạn hoặc không còn hiệu lực.")
		return
	}
	target, err := url.Parse(grant.URL)
	if err != nil || target.Scheme != "https" || !strings.HasSuffix(target.Host, ".r2.cloudflarestorage.com") || target.User != nil {
		problem(w, 502, "Chưa mở được tệp. Vui lòng thử lại.")
		return
	}
	var body io.Reader
	if grant.Method == "PUT" {
		if r.ContentLength <= 0 || r.ContentLength > grant.Size ||
			(grant.Size <= recordingPartSize && r.ContentLength != grant.Size) {
			problem(w, 400, "Kích thước tệp không hợp lệ.")
			return
		}
		body = r.Body
	}
	upstream, err := http.NewRequestWithContext(r.Context(), grant.Method, target.String(), body)
	if err != nil {
		problem(w, 502, "Chưa mở được tệp. Vui lòng thử lại.")
		return
	}
	if grant.Method == "PUT" {
		upstream.ContentLength = r.ContentLength
		if media := r.Header.Get("Content-Type"); media != "" {
			upstream.Header.Set("Content-Type", media)
		}
	} else if header := r.Header.Get("Range"); header != "" && !strings.Contains(header, ",") {
		upstream.Header.Set("Range", header)
	}
	client := *a.client
	client.Timeout = 0
	client.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	res, err := client.Do(upstream)
	if err != nil {
		problem(w, 502, "Kho video chưa phản hồi. Vui lòng thử lại.")
		return
	}
	defer res.Body.Close()
	if res.StatusCode == http.StatusRequestedRangeNotSatisfiable {
		w.Header().Set("Content-Range", res.Header.Get("Content-Range"))
		w.WriteHeader(res.StatusCode)
		return
	}
	if res.StatusCode < 200 || res.StatusCode >= 300 {
		problem(w, 502, "Chưa truyền được tệp. Vui lòng thử lại.")
		return
	}
	for _, name := range []string{"Accept-Ranges", "Content-Range", "Content-Length", "Content-Type", "Content-Disposition"} {
		if value := res.Header.Get(name); value != "" {
			w.Header().Set(name, value)
		}
	}
	w.Header().Set("X-Content-Type-Options", "nosniff")
	if grant.Method == "GET" && res.Header.Get("Content-Length") == "" && res.ContentLength >= 0 {
		w.Header().Set("Content-Length", strconv.FormatInt(res.ContentLength, 10))
	}
	w.WriteHeader(res.StatusCode)
	if r.Method != "HEAD" {
		_, _ = io.Copy(w, res.Body)
	}
}
