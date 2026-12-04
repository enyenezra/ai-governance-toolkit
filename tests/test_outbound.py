import socket

import pytest

from aigovkit import audit_transports, notification_delivery
from aigovkit.notification_delivery import AuditSink, DeliveryFailure, Webhook


def resolve_to(monkeypatch, address):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET

    def getaddrinfo(host, port, **kwargs):
        return [(family, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


def test_public_destination_is_allowed(monkeypatch):
    monkeypatch.delenv("AIGOVKIT_OUTBOUND_PRIVATE_HOSTS", raising=False)
    resolve_to(monkeypatch, "93.184.216.34")
    notification_delivery.ensure_public_destination("https://collector.example.com/")


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "192.168.0.10",
        "169.254.169.254",
        "0.0.0.0",
        "::1",
        "fc00::1",
        "fe80::1",
    ],
)
def test_non_public_destinations_are_rejected(monkeypatch, address):
    monkeypatch.delenv("AIGOVKIT_OUTBOUND_PRIVATE_HOSTS", raising=False)
    resolve_to(monkeypatch, address)
    with pytest.raises(ValueError, match="public outbound destination"):
        notification_delivery.ensure_public_destination("https://collector.example/")


def test_operator_allowlist_permits_declared_private_host(monkeypatch):
    monkeypatch.setenv(
        "AIGOVKIT_OUTBOUND_PRIVATE_HOSTS", " Collector.Internal. , other.internal"
    )
    resolve_to(monkeypatch, "10.0.0.5")
    notification_delivery.ensure_public_destination("https://collector.internal/logs")


def test_unresolvable_destination_defers_to_the_http_client(monkeypatch):
    monkeypatch.delenv("AIGOVKIT_OUTBOUND_PRIVATE_HOSTS", raising=False)

    def getaddrinfo(host, port, **kwargs):
        raise socket.gaierror(socket.EAI_NONAME, "unknown host")

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    notification_delivery.ensure_public_destination("https://example.invalid/")


@pytest.mark.parametrize("url", ["https:///missing-host", "https://[::1"])
def test_destination_requires_a_parseable_hostname(monkeypatch, url):
    monkeypatch.delenv("AIGOVKIT_OUTBOUND_PRIVATE_HOSTS", raising=False)
    with pytest.raises(ValueError):
        notification_delivery.ensure_public_destination(url)


def test_webhook_to_private_address_is_blocked_before_connecting(monkeypatch):
    resolve_to(monkeypatch, "169.254.169.254")

    def forbidden(**kwargs):
        raise AssertionError("blocked destinations must not open a client")

    monkeypatch.setattr(notification_delivery.httpx, "Client", forbidden)
    destination = Webhook.model_validate(
        {"url": "https://metadata.example/notify", "signing_key": "s" * 32}
    )
    with pytest.raises(DeliveryFailure) as blocked:
        notification_delivery.deliver_webhook(destination, {"id": "event-id"})
    assert blocked.value.code == "webhook_blocked"
    assert not blocked.value.retry


@pytest.mark.parametrize("transport", ["audit_otlp", "audit_splunk"])
def test_audit_sink_on_private_address_is_blocked_before_connecting(
    monkeypatch, transport
):
    resolve_to(monkeypatch, "10.20.30.40")

    def forbidden(**kwargs):
        raise AssertionError("blocked destinations must not open a client")

    monkeypatch.setattr(audit_transports.httpx, "Client", forbidden)
    destination = AuditSink(url="https://splunk.internal:8088/services/collector")
    event = {"id": "batch-key", "batch": {"events": []}}
    with pytest.raises(DeliveryFailure) as blocked:
        audit_transports.deliver_audit(destination, transport, event)
    assert blocked.value.code == "audit_sink_blocked"
    assert not blocked.value.retry
