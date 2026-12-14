# rehearsal only: /etc/hosts maps *.hstgr.cloud to 127.0.1.1; public DNS (DoH) answers from /tmp/fakedoh.txt
import io, json, os, socket, urllib.request
_gai, _open = socket.getaddrinfo, urllib.request.urlopen
def gai(host, port, *a, **k):
    if str(host).endswith(".hstgr.cloud"):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.1.1", port))]
    return _gai(host, port, *a, **k)
def op(req, *a, **k):
    url = getattr(req, "full_url", req)
    if str(url).startswith(("https://dns.google", "https://cloudflare-dns.com")):
        if not os.path.exists("/tmp/fakedoh.txt"):
            raise OSError("no DoH in the rehearsal")
        ip = open("/tmp/fakedoh.txt").read().strip()
        ans = [{"type": 1, "data": ip}] if str(url).endswith("type=A") else []
        return io.BytesIO(json.dumps({"Status": 0, "Answer": ans}).encode())
    return _open(req, *a, **k)
socket.getaddrinfo, urllib.request.urlopen = gai, op
