"""Goals: a target and a period, with progress counted from the activities."""

from __future__ import annotations

from datetime import datetime, timezone

from tests.conftest import register, web_login


def headers_for(client, name="lakshan") -> dict[str, str]:
    register(client, name)
    return {"Authorization": f"Bearer {web_login(client, name)}"}


def test_a_goal_can_be_made_listed_and_removed(client):
    headers = headers_for(client)
    made = client.post(
        "/api/v1/goals", headers=headers, json={"metric": "distance", "period": "week", "target": 40000}
    )
    assert made.status_code == 201, made.text
    goal = made.json()
    assert goal["metric"] == "distance"
    assert goal["progress"]["target"] == 40000
    assert goal["progress"]["percent"] == 0

    listed = client.get("/api/v1/goals", headers=headers).json()["items"]
    assert len(listed) == 1

    assert client.delete(f"/api/v1/goals/{goal['id']}", headers=headers).status_code == 204
    assert client.get("/api/v1/goals", headers=headers).json()["items"] == []


def test_progress_counts_only_this_period_and_this_metric(client):
    from app.core.db import get_engine
    from sqlalchemy.orm import Session

    headers = headers_for(client)
    user_id = client.get("/api/v1/auth/me", headers=headers).json()["id"]
    goal = client.post(
        "/api/v1/goals", headers=headers, json={"metric": "distance", "period": "week", "target": 10000}
    ).json()

    import uuid as uuidlib

    now = datetime.now(timezone.utc)
    with Session(get_engine()) as session:
        for days_ago, distance in ((0, 6000), (40, 9000)):
            session.add(
                __import__("app.modules.activities.models", fromlist=["Activity"]).Activity(
                    id=uuidlib.uuid4(),
                    user_id=uuidlib.UUID(user_id),
                    activity_type="running",
                    start_time=now.replace(hour=8) - __import__("datetime").timedelta(days=days_ago),
                    distance_m=distance,
                    total_elapsed_time_s=1800,
                    elevation_gain_m=50,
                    name="Run",
                    source="test",
                    dedup_key=f"goal-test-{days_ago}",
                )
            )
        session.commit()

    progress = client.get("/api/v1/goals", headers=headers).json()["items"][0]["progress"]
    assert progress["value"] == 6000, "last month's run must not count towards this week"
    assert progress["percent"] == 0.6


def test_a_goal_belongs_to_one_profile(client):
    headers = headers_for(client)
    goal = client.post("/api/v1/goals", headers=headers, json={"metric": "count", "target": 4}).json()

    other = headers_for(client, "sam")
    assert client.patch(f"/api/v1/goals/{goal['id']}", headers=other, json={"target": 9}).status_code == 404
    assert client.get("/api/v1/goals", headers=other).json()["items"] == []


def test_a_target_must_be_positive_and_a_metric_known(client):
    headers = headers_for(client)
    assert client.post("/api/v1/goals", headers=headers, json={"metric": "distance", "target": 0}).status_code == 422
    assert client.post("/api/v1/goals", headers=headers, json={"metric": "vibes", "target": 5}).status_code == 422
