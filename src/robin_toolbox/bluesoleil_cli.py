"""BlueSoleil (千月蓝牙) command-line control through the vendor BsSDK.dll.

This module deliberately talks to BlueSoleil's own connection database.  It does
not use Windows Bluetooth Settings and does not require desktop automation.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import struct
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol, Sequence


BTSDK_SUCCESS = 0
BTSDK_INVALID_HANDLE = 0

SERVICE_NAMES = {
    0x1101: "Serial Port",
    0x1105: "Object Push",
    0x1106: "File Transfer",
    0x1108: "Headset",
    0x110A: "Audio Source",
    0x110B: "Audio Sink (A2DP)",
    0x110C: "AVRCP Target",
    0x110E: "AVRCP Controller",
    0x1112: "Headset Audio Gateway",
    0x1115: "PAN User",
    0x1116: "Network Access Point",
    0x1117: "Group Network",
    0x111E: "Hands-Free",
    0x111F: "Hands-Free Audio Gateway",
}


class BlueSoleilError(RuntimeError):
    """Raised when BlueSoleil's native API cannot complete an operation."""


class _ConnectionProperty(ctypes.Structure):
    _fields_ = [
        ("role_and_result", ctypes.c_uint32),
        ("device_handle", ctypes.c_uint32),
        ("service_handle", ctypes.c_uint32),
        ("service_class", ctypes.c_uint16),
        ("_padding", ctypes.c_uint16),
        ("duration", ctypes.c_uint32),
        ("received_bytes", ctypes.c_uint32),
        ("sent_bytes", ctypes.c_uint32),
    ]


@dataclass(frozen=True)
class Device:
    handle: int
    name: str
    address: str
    connected: bool


@dataclass(frozen=True)
class Connection:
    handle: int
    device_handle: int
    device_name: str
    address: str
    service_handle: int
    service_class: int
    service_name: str
    duration_seconds: int
    received_bytes: int
    sent_bytes: int


class BlueSoleilAPI(Protocol):
    def list_devices(self) -> list[Device]: ...

    def list_connections(self) -> list[Connection]: ...

    def disconnect(self, handle: int) -> int: ...


class NativeBlueSoleil:
    """Thin ctypes adapter for the BlueSoleil SDK installed on this PC."""

    def __init__(self, dll_path: str | os.PathLike[str] | None = None) -> None:
        if sys.platform != "win32":
            raise BlueSoleilError("BlueSoleil CLI only supports Windows")
        self.dll_path = Path(dll_path) if dll_path else self._default_dll_path()
        if not self.dll_path.exists():
            raise BlueSoleilError(f"BsSDK.dll not found: {self.dll_path}")
        self._dll = ctypes.WinDLL(str(self.dll_path))
        self._configure_signatures()
        result = int(self._dll.Btsdk_Init())
        if result != BTSDK_SUCCESS:
            raise BlueSoleilError(f"Btsdk_Init failed with code {result}")
        self._closed = False
        if not bool(self._dll.Btsdk_IsServerConnected()):
            self.close()
            raise BlueSoleilError("BlueSoleilCS is not connected")

    @staticmethod
    def _default_dll_path() -> Path:
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        folder = "System32" if struct.calcsize("P") == 8 else "SysWOW64"
        return windir / folder / "BsSDK.dll"

    def _configure_signatures(self) -> None:
        dll = self._dll
        u8 = ctypes.c_ubyte
        u16 = ctypes.c_uint16
        u32 = ctypes.c_uint32

        dll.Btsdk_Init.argtypes = []
        dll.Btsdk_Init.restype = u32
        dll.Btsdk_Done.argtypes = []
        dll.Btsdk_Done.restype = u32
        dll.Btsdk_IsServerConnected.argtypes = []
        dll.Btsdk_IsServerConnected.restype = u8
        dll.Btsdk_IsBluetoothReady.argtypes = []
        dll.Btsdk_IsBluetoothReady.restype = u8

        dll.Btsdk_GetStoredDevicesByClass.argtypes = [u32, ctypes.POINTER(u32), ctypes.c_int]
        dll.Btsdk_GetStoredDevicesByClass.restype = ctypes.c_int
        dll.Btsdk_GetRemoteDeviceName.argtypes = [u32, ctypes.POINTER(u8), ctypes.POINTER(u16)]
        dll.Btsdk_GetRemoteDeviceName.restype = u32
        dll.Btsdk_GetRemoteDeviceAddress.argtypes = [u32, ctypes.POINTER(u8)]
        dll.Btsdk_GetRemoteDeviceAddress.restype = u32
        dll.Btsdk_IsDeviceConnected.argtypes = [u32]
        dll.Btsdk_IsDeviceConnected.restype = u8

        dll.Btsdk_StartEnumConnection.argtypes = []
        dll.Btsdk_StartEnumConnection.restype = u32
        dll.Btsdk_EnumConnection.argtypes = [u32, ctypes.POINTER(_ConnectionProperty)]
        dll.Btsdk_EnumConnection.restype = u32
        dll.Btsdk_EndEnumConnection.argtypes = [u32]
        dll.Btsdk_EndEnumConnection.restype = u32
        dll.Btsdk_Disconnect.argtypes = [u32]
        dll.Btsdk_Disconnect.restype = u32

    def close(self) -> None:
        if not getattr(self, "_closed", True):
            self._dll.Btsdk_Done()
            self._closed = True

    def __enter__(self) -> "NativeBlueSoleil":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _device_name(self, handle: int) -> str:
        buf = (ctypes.c_ubyte * 256)()
        length = ctypes.c_uint16(255)
        result = int(self._dll.Btsdk_GetRemoteDeviceName(handle, buf, ctypes.byref(length)))
        if result != BTSDK_SUCCESS:
            return f"device-{handle:08X}"
        raw = bytes(buf[: min(length.value, 255)]).split(b"\0", 1)[0]
        return raw.decode("utf-8", errors="replace")

    def _device_address(self, handle: int) -> str:
        addr = (ctypes.c_ubyte * 6)()
        result = int(self._dll.Btsdk_GetRemoteDeviceAddress(handle, addr))
        if result != BTSDK_SUCCESS:
            return ""
        # BlueSoleil stores addresses least-significant byte first.
        return ":".join(f"{value:02X}" for value in reversed(addr))

    def list_devices(self) -> list[Device]:
        capacity = 256
        handles = (ctypes.c_uint32 * capacity)()
        count = int(self._dll.Btsdk_GetStoredDevicesByClass(0, handles, capacity))
        if count < 0:
            raise BlueSoleilError(f"Btsdk_GetStoredDevicesByClass failed with code {count}")
        return [
            Device(
                handle=int(handle),
                name=self._device_name(int(handle)),
                address=self._device_address(int(handle)),
                connected=bool(self._dll.Btsdk_IsDeviceConnected(int(handle))),
            )
            for handle in handles[: min(count, capacity)]
            if handle
        ]

    def list_connections(self) -> list[Connection]:
        enum_handle = int(self._dll.Btsdk_StartEnumConnection())
        if enum_handle == BTSDK_INVALID_HANDLE:
            return []
        connections: list[Connection] = []
        try:
            while True:
                prop = _ConnectionProperty()
                connection_handle = int(self._dll.Btsdk_EnumConnection(enum_handle, ctypes.byref(prop)))
                if connection_handle == BTSDK_INVALID_HANDLE:
                    break
                connections.append(
                    Connection(
                        handle=connection_handle,
                        device_handle=int(prop.device_handle),
                        device_name=self._device_name(int(prop.device_handle)),
                        address=self._device_address(int(prop.device_handle)),
                        service_handle=int(prop.service_handle),
                        service_class=int(prop.service_class),
                        service_name=SERVICE_NAMES.get(int(prop.service_class), f"0x{prop.service_class:04X}"),
                        duration_seconds=int(prop.duration),
                        received_bytes=int(prop.received_bytes),
                        sent_bytes=int(prop.sent_bytes),
                    )
                )
        finally:
            self._dll.Btsdk_EndEnumConnection(enum_handle)
        return connections

    def disconnect(self, handle: int) -> int:
        return int(self._dll.Btsdk_Disconnect(int(handle)))

    @property
    def bluetooth_ready(self) -> bool:
        return bool(self._dll.Btsdk_IsBluetoothReady())


class BlueSoleilController:
    def __init__(self, api: BlueSoleilAPI) -> None:
        self.api = api

    @staticmethod
    def _matches(connection: Connection, name: str | None) -> bool:
        return not name or name.casefold() in connection.device_name.casefold()

    def status(self) -> dict:
        devices = self.api.list_devices()
        connections = self.api.list_connections()
        return {
            "connected": bool(connections),
            "connection_count": len(connections),
            "connections": [asdict(item) for item in connections],
            "devices": [asdict(item) for item in devices],
        }

    def disconnect_all(self, name: str | None = None, timeout: float = 5.0) -> dict:
        before = self.api.list_connections()
        targets = [item for item in before if self._matches(item, name)]
        results = []
        for item in targets:
            code = self.api.disconnect(item.handle)
            results.append({"handle": item.handle, "device_name": item.device_name, "result": code})

        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            remaining = [
                item for item in self.api.list_connections() if self._matches(item, name)
            ]
            if not remaining or time.monotonic() >= deadline:
                break
            time.sleep(0.2)

        return {
            "requested_name": name,
            "already_disconnected": len(targets) == 0,
            "attempted": len(targets),
            "results": results,
            "verified_disconnected": len(remaining) == 0,
            "remaining": [asdict(item) for item in remaining],
        }


def _emit(payload: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if "verified_disconnected" in payload:
        if payload["verified_disconnected"]:
            print("BlueSoleil connections are disconnected.")
        else:
            print("Some BlueSoleil connections remain active.", file=sys.stderr)
        print(f"Attempted: {payload['attempted']}")
        for result in payload["results"]:
            print(f"- {result['device_name']} handle=0x{result['handle']:08X} result={result['result']}")
        return
    print(f"Active connections: {payload['connection_count']}")
    for item in payload["connections"]:
        print(f"- {item['device_name']} / {item['service_name']} / 0x{item['handle']:08X}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bluesoleil-cli",
        description="Control 千月蓝牙/BlueSoleil through BsSDK.dll (no GUI automation).",
    )
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    subparsers = parser.add_subparsers(dest="command", required=True)

    status = subparsers.add_parser("status", help="list BlueSoleil devices and active service connections")
    status.add_argument("--json", action="store_true", dest="command_json")

    disconnect = subparsers.add_parser("disconnect", help="disconnect active BlueSoleil service connections")
    disconnect.add_argument("--name", help="only disconnect devices whose name contains this text")
    disconnect.add_argument("--timeout", type=float, default=5.0, help="verification timeout in seconds")
    disconnect.add_argument("--json", action="store_true", dest="command_json")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    as_json = bool(args.json or getattr(args, "command_json", False))
    try:
        with NativeBlueSoleil() as api:
            controller = BlueSoleilController(api)
            if args.command == "status":
                payload = controller.status()
                payload["bluetooth_ready"] = api.bluetooth_ready
                payload["sdk_dll"] = str(api.dll_path)
                _emit(payload, as_json)
                return 0
            payload = controller.disconnect_all(name=args.name, timeout=args.timeout)
            _emit(payload, as_json)
            return 0 if payload["verified_disconnected"] else 2
    except BlueSoleilError as exc:
        payload = {"error": str(exc), "verified_disconnected": False}
        if as_json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
