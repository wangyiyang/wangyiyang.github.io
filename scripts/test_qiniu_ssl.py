"""Unit tests for scripts/qiniu_ssl.py at its HTTP transport seam."""

import json
import unittest

import qiniu_ssl


def make_transport(routes):
    calls = []

    def transport(method, url, headers, body):
        calls.append({"method": method, "url": url, "headers": dict(headers), "body": body})
        key = (method, url)
        if key not in routes:
            return 404, b'{"error":"not found"}'
        status, payload = routes[key]
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        return status, raw

    transport.calls = calls
    return transport


class CheckDomainsTests(unittest.TestCase):
    def test_skips_renewal_when_all_domains_covered_and_valid_over_min_days(self):
        now = 1_798_000_000
        routes = {
            ("GET", "https://api.qiniu.com/domain/www.wangyiyang.cc"): (
                200,
                {"name": "www.wangyiyang.cc", "https": {"certId": "cert-1", "forceHttps": True}},
            ),
            ("GET", "https://api.qiniu.com/domain/wangyiyang.cc"): (
                200,
                {"name": "wangyiyang.cc", "https": {"certId": "cert-1", "forceHttps": True}},
            ),
            ("GET", "https://api.qiniu.com/sslcert/cert-1"): (
                200,
                {
                    "code": 200,
                    "cert": {
                        "certid": "cert-1",
                        "common_name": "www.wangyiyang.cc",
                        "dnsnames": ["wangyiyang.cc"],
                        "not_after": now + 60 * 86400,
                        "pri": "SECRET-PRIVATE-KEY-DO-NOT-LEAK",
                    },
                },
            ),
        }
        client = qiniu_ssl.QiniuSslClient("ak-test", "sk-test", http_fn=make_transport(routes))
        result = qiniu_ssl.check_domains(
            client,
            ["www.wangyiyang.cc", "wangyiyang.cc"],
            now=now,
            min_days=30,
        )
        self.assertFalse(result["needs_renewal"])
        self.assertEqual(result["reasons"], [])
        self.assertNotIn("SECRET-PRIVATE-KEY-DO-NOT-LEAK", json.dumps(result))

    def test_triggers_renewal_for_expiring_missing_or_uncovered_certs(self):
        now = 1_798_000_000
        routes = {
            ("GET", "https://api.qiniu.com/domain/expiring.example"): (
                200,
                {"https": {"certId": "cert-exp"}},
            ),
            ("GET", "https://api.qiniu.com/domain/missing.example"): (
                200,
                {"https": {}},
            ),
            ("GET", "https://api.qiniu.com/domain/wrong.example"): (
                200,
                {"https": {"certId": "cert-wrong"}},
            ),
            ("GET", "https://api.qiniu.com/sslcert/cert-exp"): (
                200,
                {
                    "cert": {
                        "certid": "cert-exp",
                        "common_name": "expiring.example",
                        "dnsnames": [],
                        "not_after": now + 30 * 86400,
                    }
                },
            ),
            ("GET", "https://api.qiniu.com/sslcert/cert-wrong"): (
                200,
                {
                    "cert": {
                        "certid": "cert-wrong",
                        "common_name": "other.example",
                        "dnsnames": [],
                        "not_after": now + 90 * 86400,
                    }
                },
            ),
        }
        client = qiniu_ssl.QiniuSslClient("ak-test", "sk-test", http_fn=make_transport(routes))
        result = qiniu_ssl.check_domains(
            client,
            ["expiring.example", "missing.example", "wrong.example"],
            now=now,
            min_days=30,
        )
        self.assertTrue(result["needs_renewal"])
        self.assertEqual(len(result["reasons"]), 3)


class DeployCertTests(unittest.TestCase):
    def test_uploads_cert_then_binds_all_domains_with_force_https_and_http2(self):
        routes = {
            ("POST", "https://api.qiniu.com/sslcert"): (200, {"certID": "new-cert-99"}),
            ("PUT", "https://api.qiniu.com/domain/www.wangyiyang.cc/httpsconf"): (200, {}),
            ("PUT", "https://api.qiniu.com/domain/wangyiyang.cc/httpsconf"): (200, {}),
        }
        transport = make_transport(routes)
        client = qiniu_ssl.QiniuSslClient("ak-test", "sk-test", http_fn=transport)

        cert_id = qiniu_ssl.deploy_cert(
            client,
            ["www.wangyiyang.cc", "wangyiyang.cc"],
            cert_name="blog-20261227",
            cert_pem="CERT-PEM",
            key_pem="KEY-PEM",
            force_https=True,
            http2_enable=True,
        )

        self.assertEqual(cert_id, "new-cert-99")
        self.assertEqual([c["method"] for c in transport.calls], ["POST", "PUT", "PUT"])
        self.assertEqual(
            json.loads(transport.calls[0]["body"].decode("utf-8")),
            {"name": "blog-20261227", "ca": "CERT-PEM", "pri": "KEY-PEM"},
        )
        for call in transport.calls[1:]:
            self.assertEqual(
                json.loads(call["body"].decode("utf-8")),
                {"certId": "new-cert-99", "forceHttps": True, "http2Enable": True},
            )
            self.assertTrue(call["headers"]["Authorization"].startswith("QBox ak-test:"))

    def test_fails_explicitly_without_leaking_key_when_upload_missing_cert_id(self):
        routes = {("POST", "https://api.qiniu.com/sslcert"): (200, {"error": "bad cert"})}
        client = qiniu_ssl.QiniuSslClient("ak-test", "sk-test", http_fn=make_transport(routes))
        with self.assertRaises(RuntimeError) as ctx:
            qiniu_ssl.deploy_cert(
                client,
                ["www.wangyiyang.cc"],
                cert_name="blog-bad",
                cert_pem="CERT-PEM",
                key_pem="SUPER-SECRET-KEY",
            )
        self.assertNotIn("SUPER-SECRET-KEY", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
