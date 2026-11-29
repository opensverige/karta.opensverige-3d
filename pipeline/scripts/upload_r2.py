"""Upload the WebP tiles in tiles-webp/ to a Cloudflare R2 bucket.

usage: python scripts/upload_r2.py <key file> [map ...] [--prefix v1] [--workers 48] [--dry]
       python scripts/upload_r2.py <key file> --check          (one small object up, read back, removed)
       python scripts/upload_r2.py <key file> --make-bucket WEUR   (create the bucket with a location hint; needs an
                                                                    "Admin Read & Write" token. The connector's own
                                                                    bucket tool has no hint and put it in North America.)

The key file is a JSON file outside the project that Gustaf writes himself, never printed here:
  { "account_id": "...", "access_key_id": "...", "secret_access_key": "...", "bucket": "..." }
(an R2 API token with "Object Read & Write" for that one bucket gives the two keys).

Cloudflare's own command-line tool takes one object at a time, so this speaks R2's S3 interface
directly: one signed PUT per tile (AWS Signature Version 4, region "auto"), many at once over
kept connections. Every object gets its content type and a one-year cache header; the tiles lie
under a version prefix (v1/), so a map that is drawn again goes up under a new prefix instead of
replacing what browsers and the CDN have cached.

What has gone up is written to <out>/uploaded-<bucket>.txt, one key per line, so a stopped run
goes on where it stopped, and a second run uploads nothing twice (each upload is a billed
"Class A" operation: the first million a month are free).

Reads   tiles-webp/<map>.dzi, tiles-webp/<map>_files/   (scripts/make_webp_tiles.py)
Writes  the bucket, tiles-webp/uploaded-<bucket>.txt, tiles-webp/upload.log

Standard library only.
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
import http.client
import json
import os
import queue
import sys
import threading
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "tiles-webp")
TYPES = {".webp": "image/webp", ".dzi": "application/xml; charset=utf-8", ".txt": "text/plain; charset=utf-8"}
CACHE = "public, max-age=31536000, immutable"


def option(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


class Bucket:
    """Signed requests to one R2 bucket over one kept connection (one Bucket per thread)."""

    def __init__(self, key):
        self.key = key
        self.host = f"{key['account_id']}.r2.cloudflarestorage.com"
        self.connection = None

    def sign(self, method, path, headers, payload_hash, now):
        stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
        headers = dict(headers, host=self.host)
        headers["x-amz-content-sha256"], headers["x-amz-date"] = payload_hash, stamp
        names = sorted(headers)
        canonical = "\n".join([method, path, "", "".join(f"{n}:{headers[n].strip()}\n" for n in names), ";".join(names), payload_hash])
        scope = f"{day}/auto/s3/aws4_request"
        to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        secret = ("AWS4" + self.key["secret_access_key"]).encode()
        for part in (day, "auto", "s3", "aws4_request"):
            secret = hmac.new(secret, part.encode(), hashlib.sha256).digest()
        signature = hmac.new(secret, to_sign.encode(), hashlib.sha256).hexdigest()
        headers["authorization"] = (f"AWS4-HMAC-SHA256 Credential={self.key['access_key_id']}/{scope}, "
                                    f"SignedHeaders={';'.join(names)}, Signature={signature}")
        del headers["host"]
        return headers

    def request(self, method, name, body=b"", headers=None):
        """One request for the object `name` (None: the bucket itself); returns (status, body). Tries again on a broken connection."""
        path = "/" + urllib.parse.quote(self.key["bucket"]) + ("" if name is None else "/" + urllib.parse.quote(name, safe="/-_.~"))
        for attempt in range(6):
            try:
                if self.connection is None:
                    self.connection = http.client.HTTPSConnection(self.host, timeout=60)
                now = datetime.datetime.now(datetime.timezone.utc)
                signed = self.sign(method, path, headers or {}, hashlib.sha256(body).hexdigest(), now)
                self.connection.request(method, path, body=body if body else None, headers=signed)
                response = self.connection.getresponse()
                answer = response.read()
                if response.status in (429, 500, 502, 503, 504):
                    raise OSError(f"HTTP {response.status}")
                return response.status, answer
            except (OSError, http.client.HTTPException):
                if self.connection is not None:
                    self.connection.close()
                self.connection = None
                if attempt == 5:
                    raise
                time.sleep(1.5 * (attempt + 1))

    def put(self, name, body, kind):
        return self.request("PUT", name, body, {"content-type": kind, "cache-control": CACHE})


def check(key):
    bucket, name = Bucket(key), "upload-check.txt"
    status, answer = bucket.put(name, b"pixelkarta\n", TYPES[".txt"])
    print(f"put: HTTP {status}" + ("" if status == 200 else " " + answer.decode("utf-8", "replace")[:300]))
    if status != 200:
        return 1
    status, answer = bucket.request("GET", name)
    print(f"get: HTTP {status}, {len(answer)} bytes, as sent: {answer == b'pixelkarta' + bytes([10])}")
    status, _ = bucket.request("DELETE", name)
    print(f"delete: HTTP {status}")
    return 0


def make_bucket(key, hint):
    body = ('<CreateBucketConfiguration xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><LocationConstraint>'
            + hint + "</LocationConstraint></CreateBucketConfiguration>").encode()
    status, answer = Bucket(key).request("PUT", None, body)
    print(f"create {key['bucket']} with hint {hint}: HTTP {status}" + ("" if status == 200 else " " + answer.decode("utf-8", "replace")[:300]))
    return 0 if status == 200 else 1


def main():
    key = json.load(open(sys.argv[1], encoding="utf-8-sig"))   # Notepad may put a byte-order mark first
    missing = [name for name in ("account_id", "access_key_id", "secret_access_key", "bucket") if not str(key.get(name, "")).strip()]
    if missing:
        raise SystemExit("the key file lacks: " + ", ".join(missing))
    key = {name: str(value).strip() for name, value in key.items()}
    if "--make-bucket" in sys.argv:
        raise SystemExit(make_bucket(key, option("--make-bucket", "WEUR")))
    if "--check" in sys.argv:
        raise SystemExit(check(key))
    prefix, workers, dry = option("--prefix", "v1"), int(option("--workers", 48)), "--dry" in sys.argv
    flags = {"--prefix", "--workers"}
    named = [a for i, a in enumerate(sys.argv[2:], 2) if not a.startswith("--") and sys.argv[i - 1] not in flags]
    stems = named or sorted(f[:-4] for f in os.listdir(SOURCE) if f.endswith(".dzi"))
    done_path = os.path.join(SOURCE, f"uploaded-{key['bucket']}.txt")
    done = set(open(done_path, encoding="utf-8").read().split("\n")) if os.path.exists(done_path) else set()
    log = open(os.path.join(SOURCE, "upload.log"), "a", encoding="utf-8")

    def say(text):
        line = time.strftime("%H:%M:%S ") + text
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    jobs = []   # (local path, object name); a map's .dzi goes last, so the map is not announced before its tiles are there
    for stem in stems:
        folder = os.path.join(SOURCE, stem + "_files")
        for level in sorted(os.listdir(folder), key=int):
            for name in os.listdir(os.path.join(folder, level)):
                if name.endswith(".webp"):
                    jobs.append((os.path.join(folder, level, name), f"{prefix}/{stem}_files/{level}/{name}"))
        jobs.append((os.path.join(SOURCE, stem + ".dzi"), f"{prefix}/{stem}.dzi"))
    todo = [job for job in jobs if job[1] not in done]
    size = sum(os.path.getsize(path) for path, _ in todo)
    say(f"{', '.join(stems)}: {len(jobs)} objects, {len(jobs) - len(todo)} already up, {len(todo)} to go ({size / 1e9:.2f} GB) to {key['bucket']}/{prefix}/")
    if dry or not todo:
        return

    work = queue.Queue()
    for job in todo:
        work.put(job)
    lock = threading.Lock()
    count = {"ok": 0, "bytes": 0, "failed": 0}
    record = open(done_path, "a", encoding="utf-8")

    def worker():
        bucket = Bucket(key)
        while True:
            try:
                path, name = work.get_nowait()
            except queue.Empty:
                return
            try:
                body = open(path, "rb").read()
                status, answer = bucket.put(name, body, TYPES[os.path.splitext(path)[1]])
                good = status == 200
            except Exception as error:
                good, status, answer = False, type(error).__name__, str(error).encode()
            with lock:
                if good:
                    count["ok"] += 1
                    count["bytes"] += len(body)
                    record.write(name + "\n")
                else:
                    count["failed"] += 1
                    if count["failed"] <= 20:
                        say(f"failed {name}: {status} {answer.decode('utf-8', 'replace')[:200]}")

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(workers)]
    t0 = time.time()
    for thread in threads:
        thread.start()
    while any(thread.is_alive() for thread in threads):
        time.sleep(30)
        with lock:
            record.flush()
            rate = count["ok"] / max(1e-9, time.time() - t0)
            left = (len(todo) - count["ok"] - count["failed"]) / max(rate, 1e-9) / 60
            say(f"{count['ok']} of {len(todo)} up ({count['bytes'] / 1e9:.2f} GB), {count['failed']} failed, {rate:.0f} a second, about {left:.0f} min left")
            if count["failed"] > 500:
                say("too many failures: stopping")
                os._exit(1)
    record.close()
    say(f"done: {count['ok']} up, {count['failed']} failed, {(time.time() - t0) / 60:.0f} min")
    raise SystemExit(1 if count["failed"] else 0)


if __name__ == "__main__":
    main()
