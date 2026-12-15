"""Booking invitations: queued on create/update of opgaver and sent individually by the mail cron."""

from datetime import datetime

import pytest
from flask import Flask
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from controllers import mail_controller, opgave_controller
from models import Base, Forløb, Mail
from utils.config import (
    MAIL_DESC_CANCEL_BOOKING_ANSVARLIG,
    MAIL_DESC_CANCEL_BOOKING_USER,
    MAIL_DESC_NEW_BOOKING_ANSVARLIG,
    MAIL_DESC_NEW_BOOKING_USER,
    MAIL_DESC_NEW_TASK_ANSVARLIG,
    MAIL_DESC_NEW_TASK_USER,
)

USER_EMAIL = "user@example.com"
ANSVARLIG_A = "a@example.com"
ANSVARLIG_B = "b@example.com"


class _TestDbClient:
    def __init__(self, engine):
        self.engine = engine

    def get_session(self):
        return Session(self.engine)


@pytest.fixture()
def db(monkeypatch):
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    client = _TestDbClient(engine)
    monkeypatch.setattr(mail_controller, "db_client", client)
    monkeypatch.setattr(opgave_controller, "db_client", client)
    return client


@pytest.fixture()
def sent(monkeypatch):
    calls = []

    def _fake_send_mail(recipient, subject, body, attachments=None, reply_to=None, meeting=None):
        calls.append({"recipient": recipient, "subject": subject, "body": body, "meeting": meeting})
        return True

    monkeypatch.setattr(mail_controller, "send_mail", _fake_send_mail)
    return calls


@pytest.fixture()
def app():
    return Flask(__name__)


def _seed_forloeb(db, is_preparation: bool = False) -> int:
    session = db.get_session()
    forloeb = Forløb(
        name="Test Person",
        admin="admin@example.com",
        author="admin@example.com",
        usermail=USER_EMAIL,
        userdq="DQ1",
        isPreparation=is_preparation,
    )
    session.add(forloeb)
    session.commit()
    forloeb_id = forloeb.ForløbID
    session.close()
    return forloeb_id


def _create(app, forloeb_id: int, booking: str | None = "2026-12-15T14:00") -> int:
    payload = {
        "title": "Kaffemøde",
        "beskrivelse": "b",
        "note": None,
        "ansvarlig": "Anne",
        "ansvarligEmail": ANSVARLIG_A,
        "result": False,
        "timestamp": "2026-12-01T10:00:00Z",
        "ForløbID": forloeb_id,
    }
    if booking is not None:
        payload["booking"] = booking
    with app.test_request_context("/", method="POST", json=payload):
        resp, status = opgave_controller.create_opgave()
    assert status == 201
    return resp.get_json()["OpgaveID"]


def _update(app, opgave_id: int, data: dict) -> None:
    with app.test_request_context("/", method="PUT", json=data):
        resp, status = opgave_controller.update_opgave(opgave_id)
    assert status == 200, resp.get_json()


def _booking_mails(db, is_sent: bool | None = False) -> list[tuple[str, str, datetime | None]]:
    session = db.get_session()
    query = session.query(Mail).filter(Mail.description.in_(mail_controller.ALL_BOOKING_DESCS))
    if is_sent is not None:
        query = query.filter(Mail.isSent.is_(is_sent))
    rows = sorted((m.recipient, m.description, m.booking) for m in query.all())
    session.close()
    return rows


def _run_cron(app) -> dict:
    with app.app_context():
        resp, status = mail_controller.send_planned_new_tasks_notifications()
    assert status == 200
    return resp.get_json()


def test_create_with_booking_queues_one_invitation_per_recipient(db, app):
    _create(app, _seed_forloeb(db))
    booking = datetime(2026, 12, 15, 14, 0)
    assert _booking_mails(db) == [
        (ANSVARLIG_A, MAIL_DESC_NEW_BOOKING_ANSVARLIG, booking),
        (USER_EMAIL, MAIL_DESC_NEW_BOOKING_USER, booking),
    ]


def test_create_in_preparation_only_queues_ansvarlig(db, app):
    _create(app, _seed_forloeb(db, is_preparation=True))
    assert [row[0] for row in _booking_mails(db)] == [ANSVARLIG_A]


def test_create_without_booking_queues_nothing(db, app):
    _create(app, _seed_forloeb(db), booking=None)
    assert _booking_mails(db, is_sent=None) == []


def test_changed_booking_updates_unsent_mail_in_place(db, app):
    opgave_id = _create(app, _seed_forloeb(db))
    _update(app, opgave_id, {"booking": "2026-12-16T09:30"})
    rows = _booking_mails(db, is_sent=None)
    assert len(rows) == 2
    assert {row[2] for row in rows} == {datetime(2026, 12, 16, 9, 30)}


def test_unchanged_booking_does_not_requeue(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    _run_cron(app)
    _update(app, opgave_id, {"booking": "2026-12-15T14:00", "title": "Nyt navn"})
    assert _booking_mails(db) == []


def test_cron_sends_each_booking_separately_with_invitation(db, app, sent):
    forloeb_id = _seed_forloeb(db)
    first = _create(app, forloeb_id)
    _create(app, forloeb_id, booking="2026-12-17T10:00")

    data = _run_cron(app)

    assert data["booking_sent"] == 4
    assert len(sent) == 4
    first_user = next(c for c in sent if c["recipient"] == USER_EMAIL and c["meeting"].uid == mail_controller._booking_uid(first))
    meeting = first_user["meeting"]
    assert meeting.method == "REQUEST"
    assert meeting.sequence == 0
    assert meeting.summary == "Kaffemøde"
    assert meeting.start.utcoffset().total_seconds() == 3600  # Europe/Copenhagen in winter
    assert (meeting.end - meeting.start).total_seconds() == 30 * 60
    assert "Kaffemøde" in first_user["body"] and "15/12-2026 kl. 14:00" in first_user["body"]
    assert f"item={first}" in first_user["body"]
    assert _booking_mails(db) == []


def test_reschedule_after_send_reuses_uid_with_higher_sequence(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    _run_cron(app)
    _update(app, opgave_id, {"booking": "2026-12-18T08:00"})
    sent.clear()

    _run_cron(app)

    assert len(sent) == 2
    for call in sent:
        assert call["meeting"].uid == mail_controller._booking_uid(opgave_id)
        assert call["meeting"].sequence == 1
        assert call["meeting"].method == "REQUEST"


def test_cleared_booking_before_send_deletes_queued_mails(db, app):
    opgave_id = _create(app, _seed_forloeb(db))
    _update(app, opgave_id, {"booking": None})
    assert _booking_mails(db, is_sent=None) == []


def test_cleared_booking_after_send_queues_cancellation(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    _run_cron(app)
    _update(app, opgave_id, {"booking": ""})

    original = datetime(2026, 12, 15, 14, 0)
    assert _booking_mails(db) == [
        (ANSVARLIG_A, MAIL_DESC_CANCEL_BOOKING_ANSVARLIG, original),
        (USER_EMAIL, MAIL_DESC_CANCEL_BOOKING_USER, original),
    ]
    sent.clear()
    _run_cron(app)
    assert {c["meeting"].method for c in sent} == {"CANCEL"}
    assert {c["meeting"].sequence for c in sent} == {1}
    assert all(c["subject"].startswith("Aflyst") for c in sent)


def test_ansvarlig_change_before_send_retargets_invitation(db, app):
    opgave_id = _create(app, _seed_forloeb(db))
    _update(app, opgave_id, {"ansvarlig": "Bo", "ansvarligEmail": ANSVARLIG_B})
    rows = _booking_mails(db)
    assert [(r[0], r[1]) for r in rows] == [
        (ANSVARLIG_B, MAIL_DESC_NEW_BOOKING_ANSVARLIG),
        (USER_EMAIL, MAIL_DESC_NEW_BOOKING_USER),
    ]


def test_ansvarlig_change_after_send_cancels_old_and_invites_new(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    _run_cron(app)
    _update(app, opgave_id, {"ansvarlig": "Bo", "ansvarligEmail": ANSVARLIG_B})
    assert [(r[0], r[1]) for r in _booking_mails(db)] == [
        (ANSVARLIG_A, MAIL_DESC_CANCEL_BOOKING_ANSVARLIG),
        (ANSVARLIG_B, MAIL_DESC_NEW_BOOKING_ANSVARLIG),
    ]


def _delete(app, opgave_id: int) -> None:
    with app.test_request_context("/", method="DELETE"):
        resp, status = opgave_controller.delete_opgave(opgave_id)
    assert status == 200, resp.get_json()


def test_delete_before_send_drops_queued_invitations(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    _delete(app, opgave_id)
    assert _booking_mails(db, is_sent=None) == []
    assert _run_cron(app)["booking_sent"] == 0


def test_delete_after_send_queues_and_sends_cancellations(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    _run_cron(app)
    _update(app, opgave_id, {"booking": "2026-12-18T08:00"})
    _run_cron(app)
    sent.clear()

    _delete(app, opgave_id)

    rescheduled = datetime(2026, 12, 18, 8, 0)
    assert _booking_mails(db) == [
        (ANSVARLIG_A, MAIL_DESC_CANCEL_BOOKING_ANSVARLIG, rescheduled),
        (USER_EMAIL, MAIL_DESC_CANCEL_BOOKING_USER, rescheduled),
    ]
    data = _run_cron(app)
    assert data["booking_sent"] == 2 and data["booking_failed"] == 0
    for call in sent:
        assert call["meeting"].method == "CANCEL"
        assert call["meeting"].uid == mail_controller._booking_uid(opgave_id)
        assert call["meeting"].sequence == 2
        assert "Kaffemøde" in call["subject"]
    assert _booking_mails(db) == []


def test_delete_after_cancellation_sent_queues_nothing(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    _run_cron(app)
    _update(app, opgave_id, {"booking": None})
    _run_cron(app)
    _delete(app, opgave_id)
    assert _booking_mails(db) == []


def test_task_card_mail_data_includes_booking_mails(db, app, sent):
    opgave_id = _create(app, _seed_forloeb(db))
    session = db.get_session()
    pending = [opgave_controller._serialize_mail(m) for m in session.query(Mail).filter_by(OpgaveID=opgave_id, isSent=False)]
    session.close()
    assert {m["booking"] for m in pending if m["description"] in mail_controller.ALL_BOOKING_DESCS} == {"2026-12-15T14:00:00"}

    _run_cron(app)
    session = db.get_session()
    mails = session.query(Mail).filter_by(OpgaveID=opgave_id).all()
    sent_mails = opgave_controller._get_last_sent_mails(mails)
    session.close()
    booking_rows = sorted((m["recipient"], m["description"]) for m in sent_mails if m["booking"])
    assert booking_rows == [
        (ANSVARLIG_A, MAIL_DESC_NEW_BOOKING_ANSVARLIG),
        (USER_EMAIL, MAIL_DESC_NEW_BOOKING_USER),
    ]


@pytest.mark.parametrize(
    ("changes", "expected_recipient"),
    [
        ({"ansvarlig": "Bo", "ansvarligEmail": ANSVARLIG_B}, ANSVARLIG_B),
        ({"ansvarligEmail": ANSVARLIG_B}, ANSVARLIG_B),
        ({"ansvarlig": "", "ansvarligEmail": ""}, None),
    ],
)
def test_changing_ansvarlig_replaces_only_unsent_task_mail(db, app, changes, expected_recipient):
    opgave_id = _create(app, _seed_forloeb(db), booking=None)
    session = db.get_session()
    opgave = session.query(mail_controller.Opgave).filter_by(OpgaveID=opgave_id).one()
    opgave.startdato = datetime(2026, 12, 15)
    opgave.slutdato = datetime(2026, 12, 16)
    session.add_all([
        Mail(OpgaveID=opgave_id, recipient=ANSVARLIG_A, subject="Old", body="Old",
             description=MAIL_DESC_NEW_TASK_ANSVARLIG, created=datetime.now(), isSent=False),
        Mail(OpgaveID=opgave_id, recipient=ANSVARLIG_A, subject="Delivered", body="Delivered",
             description=MAIL_DESC_NEW_TASK_ANSVARLIG, created=datetime.now(), isSent=True),
        Mail(OpgaveID=opgave_id, recipient=USER_EMAIL, subject="User", body="User",
             description=MAIL_DESC_NEW_TASK_USER, created=datetime.now(), isSent=False),
    ])
    session.commit()
    session.close()

    _update(app, opgave_id, changes)

    session = db.get_session()
    mails = session.query(Mail).filter_by(OpgaveID=opgave_id).all()
    task_mails = [mail for mail in mails if mail.description == MAIL_DESC_NEW_TASK_ANSVARLIG]
    assert sorted((mail.recipient, mail.isSent) for mail in task_mails) == (
        [(ANSVARLIG_A, True), (expected_recipient, False)]
        if expected_recipient else [(ANSVARLIG_A, True)]
    )
    assert len([mail for mail in mails if mail.description == MAIL_DESC_NEW_TASK_USER]) == 1
    session.close()


def test_unchanged_ansvarlig_preserves_unsent_task_mail(db, app):
    opgave_id = _create(app, _seed_forloeb(db), booking=None)
    session = db.get_session()
    session.add(Mail(
        OpgaveID=opgave_id, recipient=ANSVARLIG_A, subject="Old", body="Old",
        description=MAIL_DESC_NEW_TASK_ANSVARLIG, created=datetime.now(), isSent=False,
    ))
    session.commit()
    original_id = session.query(Mail).filter_by(OpgaveID=opgave_id).first().MailID
    session.close()

    _update(app, opgave_id, {"title": "New title"})

    session = db.get_session()
    assert [mail.MailID for mail in session.query(Mail).filter_by(OpgaveID=opgave_id)] == [original_id]
    session.close()


def test_reassignment_without_dates_removes_only_this_tasks_unsent_mails(db, app):
    forloeb_id = _seed_forloeb(db)
    opgave_id = _create(app, forloeb_id, booking=None)
    other_id = _create(app, forloeb_id, booking=None)
    session = db.get_session()
    session.add_all([
        Mail(OpgaveID=opgave_id, recipient=ANSVARLIG_A, subject="Old", body="Old",
             description=MAIL_DESC_NEW_TASK_ANSVARLIG, created=datetime.now(), isSent=False),
        Mail(OpgaveID=opgave_id, recipient=ANSVARLIG_A, subject="Duplicate", body="Duplicate",
             description=MAIL_DESC_NEW_TASK_ANSVARLIG, created=datetime.now(), isSent=False),
        Mail(OpgaveID=other_id, recipient=ANSVARLIG_A, subject="Other", body="Other",
             description=MAIL_DESC_NEW_TASK_ANSVARLIG, created=datetime.now(), isSent=False),
    ])
    session.commit()
    session.close()

    _update(app, opgave_id, {"ansvarlig": "Bo", "ansvarligEmail": ANSVARLIG_B})

    session = db.get_session()
    assert session.query(Mail).filter_by(OpgaveID=opgave_id).count() == 0
    assert session.query(Mail).filter_by(OpgaveID=other_id).count() == 1
    session.close()
