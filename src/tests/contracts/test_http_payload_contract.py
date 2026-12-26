# -*- coding: utf-8 -*-
# Copyright (C) 2024-2026 BIRU
#
# HTTP 层载荷对比基线
#
# 目的：对同一组请求，把重构前后的 HTTP 响应状态码与 JSON 载荷逐字段落盘，
# 供 compare_payloads.py 做结构 diff。与 test_user_serialization_contract.py 的区别：
# 那个测序列化器本身，这个测经过路由、权限、响应封装的真实 HTTP 响应。
#
# 用法：
#   HTTP_SNAPSHOT_DIR=证据/http-before pytest tests/contracts/test_http_payload_contract.py -q --ds=tests.settings_test
#   (改代码)
#   HTTP_SNAPSHOT_DIR=证据/http-after  pytest tests/contracts/test_http_payload_contract.py -q --ds=tests.settings_test
#   python 证据/compare_payloads.py 证据/http-before 证据/http-after

import json
import os
from pathlib import Path

import pytest

from tests.utils import factories as f

pytestmark = pytest.mark.django_db(transaction=True)

OUT_DIR = Path(
    os.environ.get(
        "HTTP_SNAPSHOT_DIR",
        Path(__file__).resolve().parents[3] / "证据" / "http-current",
    )
)


def _shape(value):
    """把每次运行都会变的值抹掉，只保留结构与类型，用于跨运行比对。"""
    if isinstance(value, dict):
        return {k: _shape(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        # 列表只保留首个元素的形状，避免条数（分页、随机顺序）影响比对
        return [_shape(value[0])] if value else []
    if isinstance(value, bool):
        return "<bool>"
    if isinstance(value, (int, float)):
        return "<number>"
    if value is None:
        return None
    return "<str>"


def _dump(name: str, response) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    body = response.data
    record = {
        "status_code": response.status_code,
        "shape": _shape(body),
    }
    (OUT_DIR / f"{name}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    assert response.status_code == 200, f"{name} 返回 {response.status_code}: {body}"


async def test_dump_users_me(client):
    user = await f.create_user()
    client.login(user)
    _dump("01_users_me", await client.get("/users/me"))


async def test_dump_users_me_delete_info(client):
    user = await f.create_user()
    client.login(user)
    _dump("02_users_me_delete_info", await client.get("/users/me/delete-info"))


async def test_dump_project_detail(client, project_template):
    project = await f.create_project(project_template)
    client.login(project.created_by)
    _dump("03_project_detail", await client.get(f"/projects/{project.b64id}"))


async def test_dump_project_memberships(client, project_template):
    project = await f.create_project(project_template)
    member = await f.create_user()
    role = await f.create_project_role(project=project, is_owner=False)
    await f.create_project_membership(user=member, project=project, role=role)
    client.login(project.created_by)
    _dump(
        "04_project_memberships",
        await client.get(f"/projects/{project.b64id}/memberships"),
    )


async def test_dump_workspace_detail(client):
    workspace = await f.create_workspace()
    client.login(workspace.created_by)
    _dump("05_workspace_detail", await client.get(f"/workspaces/{workspace.b64id}"))


async def test_dump_workspace_memberships(client):
    workspace = await f.create_workspace()
    member = await f.create_user()
    role = await f.create_workspace_role(workspace=workspace, is_owner=False)
    await f.create_workspace_membership(
        user=member, workspace=workspace, role=role
    )
    client.login(workspace.created_by)
    _dump(
        "06_workspace_memberships",
        await client.get(f"/workspaces/{workspace.b64id}/memberships"),
    )


async def test_dump_story_comments(client, project_template):
    project = await f.create_project(project_template)
    story = await f.create_story(project=project)
    await f.create_comment(
        content_object=story, created_by=project.created_by, text="baseline comment"
    )
    client.login(project.created_by)
    _dump(
        "07_story_comments",
        await client.get(f"/projects/{project.b64id}/stories/{story.ref}/comments"),
    )
