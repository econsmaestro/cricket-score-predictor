"""Fail-open contact-email checks for feedback confirmation replies."""

import dns.exception
import dns.resolver
from email_validator import EmailNotValidError, validate_email


FORMAT_ERROR = "That email address doesn't look right — check for typos"
DOMAIN_ERROR = "This email domain doesn't accept mail — check the address"
DNS_TIMEOUT_SECONDS = 2


def validate_contact_email(value):
    """Return (valid, inline_error), failing open only for DNS lookup failures."""
    if value is not None and not isinstance(value, str):
        return False, FORMAT_ERROR
    email = (value or "").strip()
    if not email:
        return True, None

    try:
        parsed = validate_email(
            email,
            check_deliverability=False,
            allow_display_name=False,
            allow_domain_literal=False,
            strict=True,
        )
    except (EmailNotValidError, ValueError, TypeError):
        return False, FORMAT_ERROR

    try:
        resolver = dns.resolver.Resolver()
        resolver.timeout = DNS_TIMEOUT_SECONDS
        resolver.lifetime = DNS_TIMEOUT_SECONDS
        try:
            mx_records = resolver.resolve(parsed.ascii_domain, "MX")
            if any(str(record.exchange).rstrip(".") for record in mx_records):
                return True, None
            # A Null MX (".") explicitly states that this domain accepts no mail.
            return False, DOMAIN_ERROR
        except dns.resolver.NoAnswer:
            pass
        except dns.resolver.NXDOMAIN:
            return False, DOMAIN_ERROR
        except (dns.exception.DNSException, OSError):
            return True, None

        try:
            a_records = resolver.resolve(parsed.ascii_domain, "A")
            return (True, None) if len(a_records) else (False, DOMAIN_ERROR)
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
            return False, DOMAIN_ERROR
        except (dns.exception.DNSException, OSError):
            return True, None
    except Exception:
        # DNS infrastructure and unexpected resolver errors must not prevent
        # users with a potentially valid address from submitting feedback.
        return True, None

