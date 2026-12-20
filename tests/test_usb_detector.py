from receiver.usb.device_detector import parse_pnp_json, parse_pnputil_output


def test_parse_apple_usb_single_and_tether():
    sample = """
    [
      {
        "FriendlyName": "Apple Mobile Device USB Device",
        "InstanceId": "USB\\\\VID_05AC&PID_12A8\\\\00008110",
        "Status": "OK",
        "Class": "USBDevice"
      },
      {
        "FriendlyName": "Apple Mobile Device Ethernet",
        "InstanceId": "USB\\\\VID_05AC&PID_12A8&MI_02\\\\00008110",
        "Status": "OK",
        "Class": "Net"
      }
    ]
    """
    devs = parse_pnp_json(sample)
    assert len(devs) == 2
    assert devs[0].vid == "05AC"
    assert devs[0].pid == "12A8"
    assert devs[0].mirroring_supported is False
    assert devs[0].is_network_tether is False
    assert devs[1].is_network_tether is True
    assert devs[1].mirroring_supported is False


def test_parse_pnputil_output():
    raw = """
Instance ID:                USB\\VID_05AC&PID_12A8\\00008160001159D401200036
Device Description:         Apple Mobile Device USB Composite Device
Class Name:                 USBDevice
Status:                     Started

Instance ID:                USB\\VID_05AC&PID_12A8&MI_00\\9&1a4536a3&0&0000
Device Description:         Apple iPhone
Class Name:                 WPD
Status:                     Started

Instance ID:                USB\\VID_1234&PID_5678\\OTHER
Device Description:         Other Device
Class Name:                 USB
Status:                     Started
"""
    devs = parse_pnputil_output(raw)
    assert len(devs) == 2
    assert devs[0].name == "Apple Mobile Device USB Composite Device"
    assert devs[0].status == "OK"
    assert devs[1].name == "Apple iPhone"
    assert devs[1].device_class == "WPD"


def test_parse_empty_and_non_apple():
    assert parse_pnp_json("") == []
    assert parse_pnp_json('{"FriendlyName": "Other", "InstanceId": "USB\\\\VID_1234&PID_5678"}') == []
