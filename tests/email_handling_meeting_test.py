"""Verify meeting invitation MIME messages without contacting SMTP."""

from datetime import datetime, timedelta, timezone
from email import message_from_string
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from rkdigi import EmailSender, MeetingInvitation


@pytest.mark.parametrize(
    ("body", "expected_types"),
    [
        ("Invitation", ["text/plain", "text/calendar"]),
        ("<p>Invitation</p>", ["text/plain", "text/html", "text/calendar"]),
    ],
)
def test_send_email_includes_outlook_invitation(body, expected_types):
    meeting = MeetingInvitation(
        start=datetime(2026, 12, 15, 14, tzinfo=timezone(timedelta(hours=1))),
        end=datetime(2026, 12, 15, 14, 30, tzinfo=timezone(timedelta(hours=1))),
    )
    with patch.object(EmailSender, "_can_connect", return_value=True), patch(
        "rkdigi.email_handling.smtplib.SMTP"
    ) as smtp:
        sender = EmailSender(sender_email="organizer@example.org")
        sender.send_email(
            recipients=("Guest", "guest@example.org"),
            cc="other@example.org",
            subject="Planning, review; next step",
            body=body,
            attachments=[("agenda.txt", b"agenda")],
            meeting=meeting,
        )

    sent = smtp.return_value.__enter__.return_value.sendmail.call_args.kwargs
    assert sent["from_addr"] == "organizer@example.org"
    assert sent["to_addrs"] == ["guest@example.org", "other@example.org"]
    message = message_from_string(sent["msg"])
    alternative = message.get_payload()[0]
    assert alternative.get_content_type() == "multipart/alternative"
    assert [part.get_content_type() for part in alternative.get_payload()] == expected_types
    assert message.get_payload()[1].get_filename() == "agenda.txt"
    calendar = alternative.get_payload()[-1]
    assert calendar.get_param("method") == "REQUEST"
    ics = calendar.get_payload(decode=True).decode("utf-8")
    assert "METHOD:REQUEST\r\nBEGIN:VEVENT\r\n" in ics
    assert "DTSTART:20261215T130000Z\r\nDTEND:20261215T133000Z" in ics
    assert "SUMMARY:Planning\\, review\\; next step" in ics
    assert "ORGANIZER:mailto:organizer@example.org" in ics
    assert "ATTENDEE;RSVP=TRUE:mailto:guest@example.org" in ics
    assert "ATTENDEE;RSVP=TRUE:mailto:other@example.org" in ics
    assert all(len(line.encode("utf-8")) <= 75 for line in ics.split("\r\n"))


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (datetime(2026, 12, 15, 14), datetime(2026, 12, 15, 15, tzinfo=timezone.utc)),
        (datetime(2026, 12, 15, 14, tzinfo=timezone.utc), datetime(2026, 12, 15, 15)),
        (datetime(2026, 12, 15, 14, tzinfo=timezone.utc), datetime(2026, 12, 15, 14, tzinfo=timezone.utc)),
    ],
)
def test_meeting_requires_aware_increasing_times(start, end):
    with pytest.raises(ValueError):
        MeetingInvitation(start=start, end=end)


def test_plain_email_keeps_original_mime_layout():
    with patch.object(EmailSender, "_can_connect", return_value=True):
        sender = EmailSender(sender_email="organizer@example.org")
    message, _, _ = sender._build_message(
        sender="organizer@example.org",
        reply_to="",
        recipients=["guest@example.org"],
        subject="Hello",
        body="Plain message",
        cc=None,
        attachments=None,
    )
    assert [part.get_content_type() for part in message.get_payload()] == ["text/plain"]


def test_meeting_accepts_later_instant_across_dst_transition():
    tz = ZoneInfo("Europe/Copenhagen")
    meeting = MeetingInvitation(
        start=datetime(2026, 10, 25, 2, 50, tzinfo=tz, fold=0),
        end=datetime(2026, 10, 25, 2, 10, tzinfo=tz, fold=1),
    )
    with patch.object(EmailSender, "_can_connect", return_value=True):
        sender = EmailSender(sender_email="organizer@example.org")
    message, _, _ = sender._build_message(
        sender="organizer@example.org",
        reply_to="",
        recipients=["guest@example.org"],
        subject="Planning",
        body="Invitation",
        cc=None,
        attachments=None,
        meeting=meeting,
    )
    calendar = message.get_payload()[0].get_payload()[-1]
    ics = calendar.get_payload(decode=True).decode("utf-8")
    assert "DTSTART:20261025T005000Z\r\nDTEND:20261025T011000Z" in ics


def test_calendar_folds_long_unicode_summary():
    meeting = MeetingInvitation(
        start=datetime(2026, 12, 15, 13, tzinfo=timezone.utc),
        end=datetime(2026, 12, 15, 14, tzinfo=timezone.utc),
    )
    with patch.object(EmailSender, "_can_connect", return_value=True):
        sender = EmailSender(sender_email="organizer@example.org")
    ics = sender._calendar_invitation(
        meeting=meeting,
        subject="Møde " * 30,
        organizer="organizer@example.org",
        attendees=["guest@example.org"],
    )
    assert all(len(line.encode("utf-8")) <= 75 for line in ics.split("\r\n"))
    assert "SUMMARY:" + "Møde " * 30 in ics.replace("\r\n ", "")


def test_cancellation_reuses_uid_and_sequence():
    meeting = MeetingInvitation(
        start=datetime(2026, 12, 15, 13, tzinfo=timezone.utc),
        end=datetime(2026, 12, 15, 14, tzinfo=timezone.utc),
        uid="task-1@example.org",
        sequence=2,
        is_cancelled=True,
        summary="Calendar title",
    )
    with patch.object(EmailSender, "_can_connect", return_value=True):
        sender = EmailSender(sender_email="organizer@example.org")
    message, _, _ = sender._build_message(
        sender="organizer@example.org",
        reply_to="",
        recipients=["guest@example.org"],
        subject="Mail subject",
        body="Cancelled",
        cc=None,
        attachments=None,
        meeting=meeting,
    )
    calendar = message.get_payload()[0].get_payload()[-1]
    assert calendar.get_param("method") == "CANCEL"
    ics = calendar.get_payload(decode=True).decode("utf-8")
    assert "METHOD:CANCEL\r\n" in ics
    assert "UID:task-1@example.org\r\nSEQUENCE:2\r\n" in ics
    assert "SUMMARY:Calendar title\r\nSTATUS:CANCELLED\r\n" in ics
