"""AirPlay pairing key management and honest FairPlay v3 status reporting.

Note on AirPlay 2 screen mirroring encryption:
- Transient pairing uses Ed25519 (identity) + X25519 (ephemeral ECDH) + AES-128-CTR.
- Modern iOS Screen Mirroring (iOS 9–18) additionally requires FairPlay SAP v3
  (`POST /fp-setup`) to unwrap the AES key for the H.264 video stream.
- iMirror Studio does NOT fabricate FairPlay responses. When UxPlay (GPLv3) is
  installed, UxPlay handles the complete FairPlay handshake and decryption.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from app.logger import get_logger

log = get_logger("receiver.pairing")


@dataclass
class PairingCapabilities:
    ed25519_available: bool
    fairplay_native: bool
    detail: str


class AirPlayPairingManager:
    """Manages receiver Ed25519 identity key and transient pairing sessions."""

    def __init__(self) -> None:
        self._ed25519_private = None
        self.public_key: bytes = b""
        self.public_key_hex: str = ""
        self.crypto_available: bool = False
        self._init_identity()

    def _init_identity(self) -> None:
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # type: ignore
                Ed25519PrivateKey,
            )
            from cryptography.hazmat.primitives.serialization import (  # type: ignore
                Encoding,
                PublicFormat,
            )

            self._ed25519_private = Ed25519PrivateKey.generate()
            pub = self._ed25519_private.public_key().public_bytes(
                encoding=Encoding.Raw,
                format=PublicFormat.Raw,
            )
            self.public_key = pub
            self.public_key_hex = pub.hex()
            self.crypto_available = True
            log.info("Initialized Ed25519 receiver identity key.")
        except ImportError:
            # Generate deterministic-length placeholder bytes ONLY for mDNS pk field
            # when cryptography is missing; pair-setup will truthfully report unavailable.
            self.public_key = b""
            self.public_key_hex = os.urandom(32).hex()
            self.crypto_available = False
            log.info(
                "Optional package 'cryptography' not installed; "
                "native AirPlay Ed25519/X25519 pairing requires 'pip install cryptography'."
            )

    def capabilities(self) -> PairingCapabilities:
        if self.crypto_available:
            detail = (
                "Ed25519/X25519 available. FairPlay SAP v3 (fp-setup) requires "
                "UxPlay backend for real iPhone H.264 stream decryption."
            )
        else:
            detail = (
                "Native pairing crypto unavailable (install 'cryptography'). "
                "FairPlay SAP v3 requires UxPlay backend."
            )
        return PairingCapabilities(
            ed25519_available=self.crypto_available,
            fairplay_native=False,
            detail=detail,
        )

    def handle_pair_setup(self, body: bytes) -> tuple[int, bytes, str]:
        """Handle AirPlay transient POST /pair-setup.

        Returns (http_status, response_body, content_type).
        """
        if not self.crypto_available or len(body) != 32:
            return (
                501 if not self.crypto_available else 400,
                b"",
                "application/octet-stream",
            )
        return (200, self.public_key, "application/octet-stream")
