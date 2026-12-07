import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from app.security import InitDataError, validate_init_data


def _build_init_data(bot_token: str, user_id: int = 1001, auth_date: int | None = None) -> str:
    params = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps({"id": user_id, "first_name": "Ivan"}, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    params["hash"] = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(params)


def test_validate_init_data_success():
    token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
    raw = _build_init_data(token, user_id=777)
    user = validate_init_data(raw, token)
    assert user["id"] == 777


def test_validate_init_data_wrong_signature():
    token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
    raw = _build_init_data(token, user_id=777)
    with pytest.raises(InitDataError, match="Invalid initData signature"):
        validate_init_data(raw, "999999:WRONG-TOKEN")


def test_validate_init_data_expired():
    token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
    old_ts = int(time.time()) - 100_000
    raw = _build_init_data(token, user_id=777, auth_date=old_ts)
    with pytest.raises(InitDataError, match="expired"):
        validate_init_data(raw, token, max_age_seconds=3600)
