"""Check and deploy SSL certificates on Qiniu CDN domains."""

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API_HOST = "api.qiniu.com"
API_BASE = f"https://{API_HOST}"


def _default_http(method, url, headers, body):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


class QiniuSslClient:
    """Minimal Qiniu CDN SSL client signed with QBox HMAC-SHA1 tokens."""

    def __init__(self, access_key, secret_key, http_fn=None):
        if not access_key or not secret_key:
            raise ValueError("QINIU_AK and QINIU_SK are required")
        self._ak = access_key
        self._sk = secret_key
        self._http = http_fn or _default_http

    def _qbox_token(self, url):
        parsed = urllib.parse.urlsplit(url)
        target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        digest = hmac.new(
            self._sk.encode("utf-8"),
            f"{target}\n".encode("utf-8"),
            hashlib.sha1,
        ).digest()
        encoded = base64.urlsafe_b64encode(digest).decode("ascii")
        return f"{self._ak}:{encoded}"

    def _request_json(self, method, path, payload=None):
        url = f"{API_BASE}{path}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {
            "Host": API_HOST,
            "Authorization": f"QBox {self._qbox_token(url)}",
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        status, raw = self._http(method, url, headers, body)
        if status < 200 or status >= 300:
            raise RuntimeError(f"Qiniu API {method} {path} failed with HTTP {status}")
        return json.loads(raw.decode("utf-8")) if raw else {}

    def get_domain(self, domain):
        return self._request_json("GET", f"/domain/{domain}")

    def get_cert_metadata(self, cert_id):
        data = self._request_json("GET", f"/sslcert/{cert_id}")
        cert = data.get("cert") or {}
        # Drop private key material immediately so callers cannot log it.
        return {
            "certid": cert.get("certid") or cert_id,
            "common_name": cert.get("common_name") or "",
            "dnsnames": list(cert.get("dnsnames") or []),
            "not_after": cert.get("not_after"),
        }

    def upload_cert(self, name, cert_pem, key_pem):
        data = self._request_json(
            "POST",
            "/sslcert",
            payload={"name": name, "ca": cert_pem, "pri": key_pem},
        )
        cert_id = data.get("certID") or data.get("certid") or ""
        if not cert_id:
            raise RuntimeError("Qiniu API POST /sslcert did not return certID")
        return cert_id

    def bind_https(self, domain, cert_id, force_https=True, http2_enable=True):
        self._request_json(
            "PUT",
            f"/domain/{domain}/httpsconf",
            payload={
                "certId": cert_id,
                "forceHttps": bool(force_https),
                "http2Enable": bool(http2_enable),
            },
        )


def _cert_covers_domain(cert_meta, domain):
    names = {cert_meta["common_name"], *cert_meta["dnsnames"]}
    target = domain.lower()
    for name in names:
        normalized = (name or "").lower()
        if normalized == target:
            return True
        if normalized.startswith("*.") and target.endswith(normalized[1:]):
            if target.count(".") == normalized.count("."):
                return True
    return False


def check_domains(client, domains, now=None, min_days=30):
    current = int(time.time() if now is None else now)
    threshold = current + min_days * 86400
    reasons = []
    details = []
    cert_cache = {}

    for domain in domains:
        info = client.get_domain(domain)
        https = info.get("https") or {}
        cert_id = https.get("certId") or ""
        if not cert_id:
            reasons.append(f"{domain}: missing certId")
            details.append({"domain": domain, "cert_id": "", "not_after": None, "covered": False})
            continue
        if cert_id not in cert_cache:
            cert_cache[cert_id] = client.get_cert_metadata(cert_id)
        cert_meta = cert_cache[cert_id]
        not_after = cert_meta["not_after"]
        covered = _cert_covers_domain(cert_meta, domain)
        details.append({
            "domain": domain,
            "cert_id": cert_id,
            "not_after": not_after,
            "days_remaining": None if not_after is None else round((not_after - current) / 86400, 1),
            "covered": covered,
        })
        if not covered:
            reasons.append(f"{domain}: certificate {cert_id} does not cover domain")
        elif not_after is None or not_after <= threshold:
            reasons.append(f"{domain}: certificate {cert_id} expires within {min_days} days")

    return {"needs_renewal": bool(reasons), "reasons": reasons, "details": details}


def deploy_cert(client, domains, cert_name, cert_pem, key_pem, force_https=True, http2_enable=True):
    cert_id = client.upload_cert(cert_name, cert_pem, key_pem)
    for domain in domains:
        client.bind_https(domain, cert_id, force_https=force_https, http2_enable=http2_enable)
    return cert_id


def _parse_domains(raw):
    domains = [item.strip() for item in raw.split(",") if item.strip()]
    if not domains:
        raise ValueError("At least one domain is required")
    return domains


def _build_parser():
    parser = argparse.ArgumentParser(description="Check and deploy Qiniu CDN SSL certificates")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Exit 0 if all certs are valid, 10 if renewal needed")
    check.add_argument("--domains", required=True)
    check.add_argument("--min-days", type=int, default=30)

    deploy = sub.add_parser("deploy", help="Upload a PEM certificate and bind it to domains")
    deploy.add_argument("--domains", required=True)
    deploy.add_argument("--name", required=True)
    deploy.add_argument("--cert-file", required=True)
    deploy.add_argument("--key-file", required=True)
    deploy.add_argument("--force-https", action="store_true")
    deploy.add_argument("--http2", action="store_true")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)
    client = QiniuSslClient(os.environ.get("QINIU_AK", ""), os.environ.get("QINIU_SK", ""))
    domains = _parse_domains(args.domains)

    if args.command == "check":
        result = check_domains(client, domains, min_days=args.min_days)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 10 if result["needs_renewal"] else 0

    with open(args.cert_file, "r", encoding="utf-8") as cert_fh:
        cert_pem = cert_fh.read()
    with open(args.key_file, "r", encoding="utf-8") as key_fh:
        key_pem = key_fh.read()
    cert_id = deploy_cert(
        client,
        domains,
        cert_name=args.name,
        cert_pem=cert_pem,
        key_pem=key_pem,
        force_https=args.force_https,
        http2_enable=args.http2,
    )
    print(json.dumps({"cert_id": cert_id, "domains": domains}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
