"""Тести нових адаптерів торрент-клієнтів (без мережі, HTTP змокано)."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from crosseedarr import torrent as torrent_lib
from crosseedarr.clients.blackhole import BlackholeClient
from crosseedarr.clients.deluge import DelugeClient
from crosseedarr.clients.freeboxdownload import FreeboxDownloadClient
from crosseedarr.clients.hadouken import HadoukenClient
from crosseedarr.clients.rtorrent import RTorrentClient
from crosseedarr.clients.transmission import TransmissionClient
from crosseedarr.clients.vuze import VuzeClient


class _Resp:
    def __init__(self, payload, text=""):
        self._payload = payload
        self.text = text
        self.status_code = 200
        self.content = text.encode("utf-8") if isinstance(text, str) else text

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _FakeSession:
    """Мінімальна заглушка requests.Session, що кличе handler(url/params) -> _Resp."""

    def __init__(self, handler):
        self.handler = handler
        self.auth = None

    def post(self, url, **kwargs):
        return self.handler(url, kwargs)

    def request(self, method, url, **kwargs):
        return self.handler(url, {"method": method, **kwargs})


def _minimal_torrent(name: str = "Test Release") -> bytes:
    info = {
        "name": name,
        "piece length": 16384,
        "pieces": b"\x00" * 20,
        "length": 1024,
    }
    return torrent_lib.bencode({"info": info})


def _xml_values(values) -> str:
    def esc(s):
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def render(v):
        if isinstance(v, bool):
            return f"<value><boolean>{1 if v else 0}</boolean></value>"
        if isinstance(v, int):
            return f"<value><i8>{v}</i8></value>"
        if isinstance(v, list):
            inner = "".join(render(x) for x in v)
            return f"<value><array><data>{inner}</data></array></value>"
        return f"<value><string>{esc(v)}</string></value>"

    inner = "".join(render(v) for v in values)
    return (
        '<?xml version="1.0"?><methodResponse><params><param>'
        f"<value><array><data>{inner}</data></array></value>"
        "</param></params></methodResponse>"
    )


class RTorrentTests(unittest.TestCase):
    def _client(self, response_xml: str) -> RTorrentClient:
        def handler(url, kwargs):
            return _Resp(None, text=response_xml)

        with mock.patch("crosseedarr.clients.rtorrent.requests.Session", lambda: _FakeSession(handler)):
            return RTorrentClient(host="localhost", port=8080)

    def test_parse_i8_and_torrents(self):
        row = [
            "Name", "HASH123", "/data/Name", "cross-seed",
            1000, 250, 10, 2000, 1, 1, 0, 0, "/data", 5, 3, 0, "",
        ]
        client = self._client(_xml_values([row]))
        torrents = client.torrents()
        self.assertEqual(len(torrents), 1)
        t = torrents[0]
        self.assertEqual(t["hash"], "hash123")
        self.assertEqual(t["name"], "Name")
        self.assertEqual(t["category"], "cross-seed")
        self.assertEqual(t["progress"], 0.75)
        self.assertEqual(t["ratio"], 2.0)
        self.assertEqual(t["state"], "downloading")
        self.assertEqual(t["size"], 1000)

    def test_trackers_and_files(self):
        tracks = self._client(_xml_values([["http://t/announce"]]))
        self.assertEqual(tracks.trackers("HASH")[0]["url"], "http://t/announce")
        files = self._client(_xml_values([["a/b.mkv", 100, 50, 100]]))
        f = files.files("HASH")[0]
        self.assertEqual(f["name"], "a/b.mkv")
        self.assertEqual(f["progress"], 0.5)

    def test_add_returns_info_hash(self):
        blob = _minimal_torrent()
        client = self._client(_xml_values([0]))
        result = client.add(blob, "/data", category="cat", paused=True)
        self.assertEqual(result, [torrent_lib.info_hash(blob)])


class DelugeTests(unittest.TestCase):
    def _client(self, handler) -> DelugeClient:
        with mock.patch("crosseedarr.clients.deluge.requests.Session", lambda: _FakeSession(handler)):
            return DelugeClient(host="localhost", port=8112, password="pw")

    def test_login_and_torrents(self):
        def handler(url, kwargs):
            method = kwargs["json"]["method"]
            if method == "auth.login":
                return _Resp({"result": True, "error": None})
            if method == "web.connected":
                return _Resp({"result": True, "error": None})
            if method == "core.get_torrents_status":
                return _Resp({"result": {"AB": {
                    "name": "N", "state": "Seeding", "progress": 100.0,
                    "total_size": 500, "save_path": "/dl", "download_payload_rate": 0,
                    "upload_payload_rate": 12, "ratio": 1.5, "label": "cat",
                    "is_finished": True, "num_seeds": 2, "content_path": "/dl/N",
                    "message": "",
                }}, "error": None})
            return _Resp({"result": None, "error": None})

        client = self._client(handler)
        ts = client.torrents()
        self.assertEqual(ts[0]["hash"], "ab")
        self.assertEqual(ts[0]["progress"], 1.0)
        self.assertEqual(ts[0]["category"], "cat")
        self.assertTrue(client.is_complete(ts[0]))

    def test_add_returns_hash(self):
        def handler(url, kwargs):
            method = kwargs["json"]["method"]
            if method == "auth.login":
                return _Resp({"result": True, "error": None})
            if method == "core.add_torrent_file":
                return _Resp({"result": "ABCDEF", "error": None})
            return _Resp({"result": None, "error": None})

        client = self._client(handler)
        self.assertEqual(client.add(_minimal_torrent(), "/dl", category="c"), ["abcdef"])


class HadoukenTests(unittest.TestCase):
    def _client(self, handler) -> HadoukenClient:
        with mock.patch("crosseedarr.clients.hadouken.requests.Session", lambda: _FakeSession(handler)):
            return HadoukenClient(host="localhost", port=7070, username="u", password="p")

    def test_list_mapping(self):
        row = [0] * 27
        row[0] = "HASH"
        row[1] = 1
        row[2] = "Name"
        row[3] = 1000
        row[4] = 500
        row[5] = 500
        row[9] = 42
        row[11] = "label"
        row[21] = ""
        row[26] = "/save"

        def handler(url, kwargs):
            method = kwargs["json"]["method"]
            if method == "webui.list":
                return _Resp({"result": {"torrents": [row]}, "error": None})
            return _Resp({"result": None, "error": None})

        client = self._client(handler)
        ts = client.torrents()
        self.assertEqual(ts[0]["hash"], "hash")
        self.assertEqual(ts[0]["progress"], 0.5)
        self.assertEqual(ts[0]["dlspeed"], 42)
        self.assertEqual(ts[0]["save_path"], "/save")

    def test_add_returns_lower_hash(self):
        def handler(url, kwargs):
            if kwargs["json"]["method"] == "webui.addTorrent":
                return _Resp({"result": "ABC123", "error": None})
            return _Resp({"result": None, "error": None})

        client = self._client(handler)
        self.assertEqual(client.add(_minimal_torrent(), "/x", category="c"), ["abc123"])

    def test_recheck_and_delete_params(self):
        calls = []

        def handler(url, kwargs):
            calls.append(kwargs["json"])
            return _Resp({"result": True, "error": None})

        client = self._client(handler)
        client.recheck("ab")
        client.delete("ab", delete_files=True)
        self.assertEqual(calls[0]["params"], ["recheck", ["AB"]])
        self.assertEqual(calls[1]["params"], ["removedata", ["AB"]])


class FreeboxTests(unittest.TestCase):
    def _client(self, handler) -> FreeboxDownloadClient:
        with mock.patch("crosseedarr.clients.freeboxdownload.requests.Session", lambda: _FakeSession(handler)):
            return FreeboxDownloadClient(host="fb", app_id="app", app_token="token")

    def test_login_and_tasks(self):
        import base64

        state = {"challenge": False}

        def handler(url, kwargs):
            if url.endswith("/login") and kwargs.get("method", "GET") == "GET":
                return _Resp({"success": True, "result": {"challenge": "chal"}})
            if url.endswith("/login/session"):
                return _Resp({"success": True, "result": {"session_token": "tok"}})
            if url.endswith("/downloads/") and kwargs.get("method", "GET") == "GET":
                d = base64.b64encode(b"/dl").decode()
                return _Resp({"success": True, "result": [{
                    "type": "bt", "info_hash": "AB", "name": "N", "status": "done",
                    "rx_pct": 10000, "size": 500, "download_dir": d,
                    "tx_bytes": 100, "rx_bytes": 50, "rx_rate": 0, "tx_rate": 7,
                }]})
            return _Resp({"success": True, "result": {}})

        client = self._client(handler)
        ts = client.torrents()
        self.assertEqual(ts[0]["hash"], "ab")
        self.assertEqual(ts[0]["progress"], 1.0)
        self.assertEqual(ts[0]["save_path"], "/dl")
        self.assertEqual(ts[0]["ratio"], 2.0)
        self.assertTrue(client.is_complete(ts[0]))


class BlackholeTests(unittest.TestCase):
    def test_add_list_delete(self):
        with tempfile.TemporaryDirectory() as d:
            client = BlackholeClient(torrent_folder=d)
            blob = _minimal_torrent("My Release")
            h = client.add(blob, "/x")[0]
            self.assertEqual(h, torrent_lib.info_hash(blob))
            self.assertTrue(os.path.exists(os.path.join(d, "My Release.torrent")))
            self.assertEqual(client.torrents(), [])
            self.assertIsNone(client.torrent(h))
            self.assertEqual(client.trackers(h), [])
            self.assertEqual(client.files(h), [])
            self.assertFalse(client.is_complete({}))
            client.delete(h, delete_files=False)
            self.assertFalse(os.path.exists(os.path.join(d, "My Release.torrent")))


class VuzeTests(unittest.TestCase):
    def test_subclass_of_transmission(self):
        self.assertTrue(issubclass(VuzeClient, TransmissionClient))


if __name__ == "__main__":
    unittest.main()
