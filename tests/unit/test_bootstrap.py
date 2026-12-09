"""
Unit tests for the startup bootstrap's first admin account.

No Docker stack required: the database session is replaced by a fake.

Run with:
    cd tests/unit && pytest test_bootstrap.py -v
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from app.services import bootstrap
from app.services.auth_service import verify_password


def fake_session(existing):
    """An AsyncSessionLocal stand-in whose one query returns `existing`."""
    result = MagicMock()
    result.scalars.return_value.first.return_value = existing
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=db)
    factory.return_value.__aexit__ = AsyncMock(return_value=False)
    return factory, db


async def test_first_admin_is_created_when_none_exists():
    factory, db = fake_session(existing=None)
    with (
        patch.object(bootstrap, "AsyncSessionLocal", factory),
        patch.object(bootstrap.settings, "ADMIN_USERNAME", "Admin"),
        patch.object(bootstrap.settings, "ADMIN_PASSWORD", "s3cret-pass"),
    ):
        await bootstrap._create_admin_if_missing()
    user = db.add.call_args.args[0]
    assert (user.username, user.role) == ("admin", "ADMIN")
    assert verify_password("s3cret-pass", user.password_hash)
    db.commit.assert_awaited_once()


async def test_existing_admin_is_left_alone():
    factory, db = fake_session(existing=MagicMock(role="ADMIN"))
    with patch.object(bootstrap, "AsyncSessionLocal", factory):
        await bootstrap._create_admin_if_missing()
    db.add.assert_not_called()
    db.commit.assert_not_awaited()
