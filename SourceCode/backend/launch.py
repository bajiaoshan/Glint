"""Glint V1.0 — Local HTTP & iPhone LAN HTTPS Launcher."""

from __future__ import annotations

import argparse
import datetime
import ipaddress
import socket
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
CERT_DIR = ROOT / "SourceCode" / "backend" / "data" / "certs"


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def ensure_local_https_cert(lan_ip: str) -> tuple[Path, Path]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    CERT_DIR.mkdir(parents=True, exist_ok=True)
    cert_path = CERT_DIR / "glint_local.pem"
    key_path = CERT_DIR / "glint_local.key"

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Glint Local iOS Server")])
    sans = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    try:
        sans.append(x509.IPAddress(ipaddress.ip_address(lan_ip)))
    except ValueError:
        pass

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(sans), critical=False)
        .sign(key, hashes.SHA256())
    )

    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch Glint iOS Mobile Web App & Local AI Backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--https", action="store_true", help="Enable LAN HTTPS for real iPhone camera access")
    args = parser.parse_args()

    sys.path.insert(0, str(ROOT / "SourceCode"))

    if args.https:
        lan_ip = get_lan_ip()
        cert, key = ensure_local_https_cert(lan_ip)
        print(f"Glint iOS HTTPS ready: https://{lan_ip}:{args.port} (local: https://127.0.0.1:{args.port})")
        uvicorn.run(
            "backend.server:app",
            host="0.0.0.0",
            port=args.port,
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
            log_level="warning",
        )
    else:
        print(f"Glint ready: http://{args.host}:{args.port}")
        uvicorn.run("backend.server:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
