"""MicroPython receiver for TechLens CORRIDA UART frames.

The HUSKYLENS runs the vision code in C and streams binary result frames.
This module only parses those results on the ESP32; it does not process images.
"""

import time


class TechLensError(Exception):
    """Base exception for TechLens receiver errors."""


class TechLens:
    BAUDRATE = 115200
    HEADER = b"HK"
    VERSION = 1
    OP_RESULT = 0x82
    SOURCE_CORRIDA = 6
    MAX_ITEMS = 8
    FRAME_TIMEOUT_MS = 250

    STATE_NAMES = {
        0: "none",
        1: "full",
        2: "left_and_dash",
        3: "dash_and_right",
        4: "both_edges",
        5: "left_only",
        6: "right_only",
    }

    def __init__(
        self,
        uart=None,
        *,
        rx=18,
        tx=-1,
        uart_id=2,
        baudrate=BAUDRATE,
        timeout=0
    ):
        """Create a receiver.

        Pass an existing machine.UART or let the class create one.
        Defaults match TechLens ESP32-S3 wiring:
        HUSKYLENS IO35/TX -> ESP32-S3 GPIO18/RX.
        """

        if uart is None:
            try:
                from machine import UART
            except ImportError as exc:
                raise TechLensError(
                    "machine.UART is unavailable"
                ) from exc

            uart = UART(
                uart_id,
                baudrate=baudrate,
                bits=8,
                parity=None,
                stop=1,
                rx=rx,
                tx=tx,
                timeout=timeout
            )

        self.uart = uart
        self._buffer = bytearray()
        self.frames_received = 0
        self.invalid_frames = 0
        self.bytes_received = 0
        self.last_frame = None

    @staticmethod
    def _u16(data, offset):
        return data[offset] | (data[offset + 1] << 8)

    @staticmethod
    def _i16(data, offset):
        value = data[offset] | (data[offset + 1] << 8)
        return value - 65536 if value & 0x8000 else value

    @staticmethod
    def _u32(data, offset):
        return (
            data[offset]
            | (data[offset + 1] << 8)
            | (data[offset + 2] << 16)
            | (data[offset + 3] << 24)
        )

    @staticmethod
    def crc16(data, start=0, end=None):
        """CRC-16/CCITT-FALSE used by TechLens UART framing."""

        if end is None:
            end = len(data)

        crc = 0xFFFF

        for index in range(start, end):
            crc ^= data[index] << 8

            for _ in range(8):
                if crc & 0x8000:
                    crc = ((crc << 1) ^ 0x1021) & 0xFFFF
                else:
                    crc = (crc << 1) & 0xFFFF

        return crc

    def _decode(self, frame):
        if (
            len(frame) < 20
            or frame[2] != self.VERSION
            or frame[3] != self.OP_RESULT
        ):
            return None

        payload_size = self._u16(frame, 6)

        if payload_size < 10 or payload_size > 160:
            return None

        if len(frame) != 10 + payload_size:
            return None

        expected_crc = self._u16(frame, 8 + payload_size)
        calculated_crc = self.crc16(frame, 2, 8 + payload_size)

        if expected_crc != calculated_crc:
            return None

        payload = frame[8:8 + payload_size]
        count = payload[5]

        if payload[4] != self.SOURCE_CORRIDA:
            return None

        if count > self.MAX_ITEMS:
            return None

        if payload_size != 10 + count * 16:
            return None

        result = {
            "sequence": self._u16(frame, 4),
            "frame": self._u32(payload, 0),
            "width": self._u16(payload, 6),
            "height": self._u16(payload, 8),
            "left_x": None,
            "dash_x": None,
            "right_x": None,
            "center_x": None,
            "curvature": None,
            "confidence": 0,
            "state": 0,
            "state_name": self.STATE_NAMES[0],
            "trajectory": [None, None, None, None],
        }

        for item_index in range(count):
            offset = 10 + item_index * 16

            item_id = self._u16(payload, offset + 2)
            x = self._u16(payload, offset + 4)

            if item_id == 1:
                result["left_x"] = x

            elif item_id == 2:
                result["right_x"] = x

            elif item_id == 3:
                result["dash_x"] = x

            elif item_id == 4:
                result["center_x"] = x
                result["state"] = payload[offset + 1]

                result["state_name"] = self.STATE_NAMES.get(
                    result["state"],
                    "unknown"
                )

                result["confidence"] = (
                    self._u16(payload, offset + 12) // 10
                )

                result["curvature"] = self._i16(
                    payload,
                    offset + 14
                )

            elif 5 <= item_id <= 8:
                result["trajectory"][item_id - 5] = x

        return result

    def poll(self):
        """Read available bytes; return one decoded frame or None."""

        waiting = self.uart.any()

        if waiting:
            chunk = self.uart.read(waiting)

            if chunk:
                self.bytes_received += len(chunk)
                self._buffer.extend(chunk)

        while len(self._buffer) >= 2:
            start = self._buffer.find(self.HEADER)

            if start < 0:
                keep = (
                    1
                    if self._buffer[-1] == ord("H")
                    else 0
                )

                if keep:
                    self._buffer = bytearray(self._buffer[-1:])
                else:
                    self._buffer = bytearray()

                break

            if start > 0:
                self._buffer = bytearray(self._buffer[start:])

            if len(self._buffer) < 8:
                break

            payload_size = self._u16(self._buffer, 6)

            if payload_size < 10 or payload_size > 160:
                self._buffer = bytearray(self._buffer[1:])
                self.invalid_frames += 1
                continue

            frame_size = 10 + payload_size

            if len(self._buffer) < frame_size:
                break

            packet = bytes(self._buffer[:frame_size])

            self._buffer = bytearray(
                self._buffer[frame_size:]
            )

            result = self._decode(packet)

            if result is None:
                self.invalid_frames += 1
                continue

            self.frames_received += 1

            result["received_ms"] = time.ticks_ms()
            self.last_frame = result

            return result

        return None

    def read(self, timeout_ms=0):
        """Wait up to timeout_ms and return a frame, or None."""

        if timeout_ms <= 0:
            return self.poll()

        start = time.ticks_ms()

        while time.ticks_diff(
            time.ticks_ms(),
            start
        ) < timeout_ms:

            result = self.poll()

            if result is not None:
                return result

            time.sleep_ms(1)

        return None

    def is_fresh(self, max_age_ms=1000):
        """Check whether the latest decoded result is recent."""

        if self.last_frame is None:
            return False

        return (
            time.ticks_diff(
                time.ticks_ms(),
                self.last_frame["received_ms"]
            ) <= max_age_ms
        )

    def get_data(self, timeout_ms=0):
        """Return the next frame or the latest decoded frame."""

        result = self.read(timeout_ms)

        return result if result is not None else self.last_frame


# Backward-compatible names.
FiraVision = TechLens
FiraVisionError = TechLensError
