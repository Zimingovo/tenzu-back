# Copyright (C) 2024-2026 BIRU
#
# 用户序列化层契约测试（重构基线）
#
# 目的：把 users.serializers 的对外形态（字段集合、别名、编码方式）冻结成可执行契约，
# 使「重构序列化逻辑」这类改动一旦改变 HTTP 响应结构就会立刻失败。
#
# 背景：UserNestedSerializer 被 8 个模块复用（comments / memberships / notifications /
# projects events / stories assignments / stories comments ...），任一字段增删都会
# 顺着嵌套传播到这些接口的响应里，而现有测试没有任何一条断言过它的字段集合。
#
# 快照更新方式：UPDATE_SNAPSHOTS=1 pytest tests/contracts -q --ds=tests.settings_test

import json
import os
from pathlib import Path

import pytest

from commons.utils.uuid import decode_b64str_to_uuid
from tests.utils import factories as f
from users.serializers import UserSearchSerializer, UserSerializer
from users.serializers.nested import UserNestedSerializer

pytestmark = pytest.mark.django_db

SNAPSHOT_DIR = Path(__file__).parent / "snapshots"
UPDATE_SNAPSHOTS = os.environ.get("UPDATE_SNAPSHOTS") == "1"

# 契约条目：contracts:user-serialization#C1
NESTED_FIELDS = {"id", "username", "full_name", "color", "email"}
# 契约条目：contracts:user-serialization#C2
USER_FIELDS = NESTED_FIELDS | {"lang"}
# 契约条目：contracts:user-serialization#C3
SEARCH_FIELDS = NESTED_FIELDS | {"user_is_member", "user_has_pending_invitation"}

# 禁止出现在任何用户相关响应里的字段（不变量：用户隐私不得经序列化泄漏）
# 对应 invariants.yaml 中「禁止状态」类条目
FORBIDDEN_FIELDS = {
    "password",
    "is_staff",
    "is_superuser",
    "is_active",
    "last_login",
    "date_joined",
    "email_verified",
    "auth_data",
}


def test_C1_user_nested_field_set_is_frozen():
    assert set(UserNestedSerializer.model_fields) == NESTED_FIELDS


def test_C2_user_serializer_field_set_is_frozen():
    assert set(UserSerializer.model_fields) == USER_FIELDS


def test_C3_user_search_serializer_field_set_is_frozen():
    assert set(UserSearchSerializer.model_fields) == SEARCH_FIELDS


@pytest.mark.parametrize(
    "schema",
    [UserNestedSerializer, UserSerializer, UserSearchSerializer],
    ids=["nested", "user", "search"],
)
def test_no_forbidden_field_exposed(schema):
    leaked = set(schema.model_fields) & FORBIDDEN_FIELDS
    assert not leaked, f"{schema.__name__} 泄漏了禁止暴露的字段: {leaked}"


def test_nested_payload_alias_and_encoding():
    """响应键名必须是 camelCase（BaseSchema.alias_generator=to_camel），id 必须是 UUIDB64。"""
    user = f.sync_create_user(
        username="contract-user",
        email="contract@example.com",
        full_name="Contract User",
        color=3,
    )
    payload = UserNestedSerializer.model_validate(user).model_dump(by_alias=True)

    assert set(payload) == {
        "id",
        "username",
        "fullName",
        "color",
        "email",
    }, "响应键名集合发生变化"
    assert payload["fullName"] == "Contract User"
    assert isinstance(payload["color"], int)

    # id 必须是能还原成 UUID 的 base64 串
    assert decode_b64str_to_uuid(payload["id"]) == user.id


def _normalize(payload: dict) -> dict:
    """把每次运行都会变的字段抹平，只比对结构。"""
    normalized = dict(payload)
    if "id" in normalized:
        normalized["id"] = "<uuid>"
    return normalized


def _assert_snapshot(name: str, payload: dict) -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path = SNAPSHOT_DIR / f"{name}.json"
    normalized = _normalize(payload)

    if UPDATE_SNAPSHOTS or not path.exists():
        path.write_text(
            json.dumps(normalized, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        pytest.skip(f"已写入快照 {path.name}")

    expected = json.loads(path.read_text(encoding="utf-8"))
    assert normalized == expected, (
        f"序列化输出与快照 {path.name} 不一致：\n"
        f"  期望: {expected}\n  实际: {normalized}"
    )


def test_nested_payload_snapshot():
    user = f.sync_create_user(
        username="snapshot-user",
        email="snapshot@example.com",
        full_name="Snapshot User",
        color=5,
    )
    payload = UserNestedSerializer.model_validate(user).model_dump(by_alias=True)
    _assert_snapshot("user_nested", payload)


def test_user_payload_snapshot():
    user = f.sync_create_user(
        username="snapshot-user-2",
        email="snapshot2@example.com",
        full_name="Snapshot User 2",
        color=5,
    )
    if not hasattr(user, "lang"):
        pytest.skip("User 模型没有 lang 字段")
    payload = UserSerializer.model_validate(user).model_dump(by_alias=True)
    _assert_snapshot("user_full", payload)