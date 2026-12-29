from robin_toolbox.bluesoleil_cli import BlueSoleilController, Connection, Device


def connection(handle: int, name: str) -> Connection:
    return Connection(
        handle=handle,
        device_handle=handle + 100,
        device_name=name,
        address="AA:BB:CC:DD:EE:FF",
        service_handle=handle + 200,
        service_class=0x110B,
        service_name="Audio Sink (A2DP)",
        duration_seconds=10,
        received_bytes=20,
        sent_bytes=30,
    )


class FakeAPI:
    def __init__(self, connections):
        self.connections = list(connections)
        self.disconnected = []

    def list_devices(self):
        connected_names = {item.device_name for item in self.connections}
        return [
            Device(101, "猫王小王子OTR", "AA:BB:CC:DD:EE:FF", "猫王小王子OTR" in connected_names),
            Device(102, "W20_L", "00:87:53:15:5B:32", "W20_L" in connected_names),
        ]

    def list_connections(self):
        return list(self.connections)

    def disconnect(self, handle):
        self.disconnected.append(handle)
        self.connections = [item for item in self.connections if item.handle != handle]
        return 0


def test_disconnect_all_is_verified():
    api = FakeAPI([connection(1, "猫王小王子OTR"), connection(2, "猫王小王子OTR")])
    result = BlueSoleilController(api).disconnect_all(timeout=0)

    assert result["attempted"] == 2
    assert result["verified_disconnected"] is True
    assert result["already_disconnected"] is False
    assert api.disconnected == [1, 2]


def test_disconnect_is_idempotent_when_already_disconnected():
    api = FakeAPI([])
    result = BlueSoleilController(api).disconnect_all(timeout=0)

    assert result["attempted"] == 0
    assert result["already_disconnected"] is True
    assert result["verified_disconnected"] is True


def test_disconnect_name_filter_leaves_other_device_connected():
    api = FakeAPI([connection(1, "猫王小王子OTR"), connection(2, "W20_L")])
    result = BlueSoleilController(api).disconnect_all(name="猫王", timeout=0)

    assert result["verified_disconnected"] is True
    assert api.disconnected == [1]
    assert [item.device_name for item in api.connections] == ["W20_L"]


def test_status_reports_connections_and_devices():
    api = FakeAPI([connection(1, "猫王小王子OTR")])
    result = BlueSoleilController(api).status()

    assert result["connected"] is True
    assert result["connection_count"] == 1
    assert result["connections"][0]["device_name"] == "猫王小王子OTR"
    assert result["devices"][0]["connected"] is True
