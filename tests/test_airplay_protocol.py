import plistlib

from receiver.airplay.plist_utils import build_airplay_txt_records, build_server_info_plist
from receiver.airplay.rtsp_server import AirPlayRequest, AirPlayRTSPServer
from receiver.discovery.mdns_service import AirPlayMDNSService


def test_airplay_txt_and_info_plist():
    txt = build_airplay_txt_records("02:11:22:33:44:55", "aa" * 32)
    assert txt["deviceid"] == "02:11:22:33:44:55"
    assert txt["vv"] == "2"
    assert "pk" in txt

    raw = build_server_info_plist("02:11:22:33:44:55", "iMirror Test", 1920, 1080, 60)
    parsed = plistlib.loads(raw)
    assert parsed["name"] == "iMirror Test"
    assert parsed["displays"][0]["width"] == 1920
    assert parsed["displays"][0]["maxFPS"] == 60


def test_rtsp_server_handlers_are_honest():
    srv = AirPlayRTSPServer(receiver_name="TestPC", device_id="02:AA:BB:CC:DD:EE")

    # OPTIONS
    resp = srv.handle_request(AirPlayRequest("OPTIONS", "*", "RTSP/1.0", {"cseq": "1"}), "192.168.1.5")
    assert b"200 OK" in resp and b"CSeq: 1" in resp

    # GET /info returns valid binary plist
    resp_info = srv.handle_request(AirPlayRequest("GET", "/info", "RTSP/1.0", {"cseq": "2"}), "192.168.1.5")
    assert b"200 OK" in resp_info
    body = resp_info.split(b"\r\n\r\n", 1)[1]
    assert plistlib.loads(body)["name"] == "TestPC"

    # POST /fp-setup must honestly return 501 (never fake FairPlay)
    resp_fp = srv.handle_request(AirPlayRequest("POST", "/fp-setup", "RTSP/1.0", {"cseq": "3"}, b"\x00" * 16), "192.168.1.5")
    assert b"501 Not Implemented" in resp_fp

    # SETUP must honestly return 501 on native stub
    resp_setup = srv.handle_request(AirPlayRequest("SETUP", "rtsp://host/1", "RTSP/1.0", {"cseq": "4"}), "192.168.1.5")
    assert b"501 Not Implemented" in resp_setup


def test_mdns_response_packet_contains_airplay_records():
    svc = AirPlayMDNSService(
        receiver_name="iMirror-Unit",
        device_id="02:11:22:33:44:55",
        rtsp_port=7000,
        raop_port=5000,
        ip_override="192.168.1.10",
    )
    svc.advertised_ip = "192.168.1.10"
    pkt = svc._build_response_packet(ttl=120)
    assert b"_airplay" in pkt
    assert b"_raop" in pkt
    assert b"iMirror-Unit" in pkt
