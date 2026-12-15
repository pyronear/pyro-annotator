import json
from datetime import datetime, timedelta, UTC

import pytest
from httpx import AsyncClient

from app.models import (
    Sequence,
    SequenceAnnotation,
    SequenceAnnotationProcessingStage,
    SourceApi,
)

now = datetime.now(UTC)


@pytest.mark.asyncio
async def test_create_sequence(authenticated_client: AsyncClient):
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "100",
        "camera_name": "test_cam",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "is_wildfire_alertapi": "wildfire_smoke",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    sequence = response.json()
    assert "id" in sequence
    assert sequence["source_api"] == payload["source_api"]
    assert sequence["is_wildfire_alertapi"] == "wildfire_smoke"
    assert sequence["camera_name"] == payload["camera_name"]


@pytest.mark.asyncio
async def test_get_sequence(authenticated_client: AsyncClient):
    sequence_id = 1
    response = await authenticated_client.get(f"/sequences/{sequence_id}")
    if response.status_code == 200:
        seq = response.json()
        assert seq["id"] == sequence_id
        assert "camera_name" in seq
    else:
        assert response.status_code in (404, 422)


@pytest.mark.asyncio
async def test_list_sequences(authenticated_client: AsyncClient):
    response = await authenticated_client.get("/sequences/")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data
    assert "page" in data
    assert "pages" in data
    assert "size" in data
    assert isinstance(data["items"], list)


@pytest.mark.asyncio
async def test_delete_sequence_refuses_an_imported_one(
    authenticated_client: AsyncClient, sequence_session
):
    """Imported sequences are part of the import record and are not deletable.

    Only lanes a human added (is_manual) may be removed — see
    test_delete_sequence_guard.py for both sides of that rule. Retiring an
    imported object is a reclassification, not a deletion.
    """
    sequence_id = 1
    delete_response = await authenticated_client.delete(f"/sequences/{sequence_id}")
    assert delete_response.status_code in (409, 404)

    if delete_response.status_code == 409:
        # Refused, so it is still there.
        get_response = await authenticated_client.get(f"/sequences/{sequence_id}")
        assert get_response.status_code == 200


@pytest.mark.asyncio
async def test_create_sequence_without_is_wildfire_alertapi(
    authenticated_client: AsyncClient,
):
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "101",
        "camera_name": "test_cam_no_wildfire",
        "camera_id": "101",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    sequence = response.json()
    assert "id" in sequence
    assert sequence["source_api"] == payload["source_api"]
    assert sequence["is_wildfire_alertapi"] is None
    assert sequence["camera_name"] == payload["camera_name"]


@pytest.mark.asyncio
async def test_create_sequence_with_is_wildfire_alertapi_true(
    authenticated_client: AsyncClient,
):
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "102",
        "camera_name": "test_cam_true",
        "camera_id": "102",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "is_wildfire_alertapi": "wildfire_smoke",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    sequence = response.json()
    assert "id" in sequence
    assert sequence["source_api"] == payload["source_api"]
    assert sequence["is_wildfire_alertapi"] == "wildfire_smoke"
    assert sequence["camera_name"] == payload["camera_name"]


@pytest.mark.asyncio
async def test_list_sequences_with_include_annotation(
    authenticated_client: AsyncClient,
):
    """Test including annotation data in sequences response"""
    response = await authenticated_client.get("/sequences/?include_annotation=true")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data
    assert "page" in data
    assert isinstance(data["items"], list)

    # Check that annotation field exists (can be null for sequences without annotations)
    if data["items"]:
        first_item = data["items"][0]
        assert "annotation" in first_item
        # If annotation exists, verify it has the expected fields
        if first_item["annotation"]:
            annotation = first_item["annotation"]
            assert "id" in annotation
            assert "processing_stage" in annotation
            assert "has_smoke" in annotation
            assert "has_false_positives" in annotation
            assert "has_missed_smoke" in annotation
            assert "annotation" in annotation


@pytest.mark.asyncio
async def test_list_sequences_filter_by_processing_stage(
    authenticated_client: AsyncClient,
):
    """Test filtering sequences by processing stage"""
    # Test filtering by specific processing stage
    response = await authenticated_client.get("/sequences/?processing_stage=imported")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data

    # Test filtering by no_annotation
    response = await authenticated_client.get(
        "/sequences/?processing_stage=no_annotation"
    )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data


@pytest.mark.asyncio
async def test_list_sequences_filter_by_multiple_processing_stages(
    authenticated_client: AsyncClient,
):
    """Repeated processing_stage params OR the stages together."""
    now = datetime.now(UTC)

    # Three sequences whose annotations will sit at three different stages
    stage_by_alert_id = {
        "9101": "seq_annotation_done",
        "9102": "annotated",
        "9103": "ready_to_annotate",
    }
    sequence_ids = {}
    for i, alert_api_id in enumerate(stage_by_alert_id, 1):
        seq_data = {
            "source_api": "pyronear_french",
            "alert_api_id": alert_api_id,
            "camera_name": f"Multi Stage Camera {i}",
            "camera_id": str(910 + i),
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.5",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        }
        response = await authenticated_client.post("/sequences/", data=seq_data)
        assert response.status_code == 201
        sequence_ids[alert_api_id] = response.json()["id"]

    # One detection per sequence (required for bbox validation)
    import io

    from PIL import Image

    detection_ids = {}
    for i, (alert_api_id, seq_id) in enumerate(sequence_ids.items(), 1):
        detection_payload = {
            "sequence_id": str(seq_id),
            "alert_api_id": str(9200 + i),
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "algo_predictions": json.dumps(
                {
                    "predictions": [
                        {
                            "xyxyn": [0.1, 0.1, 0.2, 0.2],
                            "confidence": 0.85,
                            "class_name": "smoke",
                        }
                    ]
                }
            ),
        }
        img = Image.new("RGB", (100, 100), color="red")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)
        files = {"file": ("test.jpg", img_bytes, "image/jpeg")}
        response = await authenticated_client.post(
            "/detections/", data=detection_payload, files=files
        )
        assert response.status_code == 201
        detection_ids[alert_api_id] = response.json()["id"]

    # Annotations: smoke lane parked at seq_annotation_done, FP-only lane at
    # annotated, and one still ready_to_annotate (must be excluded from union)
    for alert_api_id, stage in stage_by_alert_id.items():
        is_smoke = stage == "seq_annotation_done"
        annotation_data = {
            "sequence_id": sequence_ids[alert_api_id],
            "has_smoke": is_smoke,
            "has_false_positives": not is_smoke,
            "false_positive_types": [] if is_smoke else ["antenna"],
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {
                        "is_smoke": is_smoke,
                        "false_positive_types": [] if is_smoke else ["antenna"],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[alert_api_id],
                                "xyxyn": [0.1, 0.1, 0.2, 0.2],
                            }
                        ],
                    }
                ]
            },
            "processing_stage": stage,
        }
        response = await authenticated_client.post(
            "/annotations/sequences/", json=annotation_data
        )
        assert response.status_code == 201

    # Union query returns the seq_annotation_done and annotated sequences,
    # but not the ready_to_annotate one
    response = await authenticated_client.get(
        "/sequences/?processing_stage=seq_annotation_done"
        "&processing_stage=annotated&include_annotation=true"
    )
    assert response.status_code == 200
    items = response.json()["items"]
    returned_ids = {item["id"] for item in items}
    assert sequence_ids["9101"] in returned_ids
    assert sequence_ids["9102"] in returned_ids
    assert sequence_ids["9103"] not in returned_ids
    for item in items:
        assert item["annotation"]["processing_stage"] in (
            "seq_annotation_done",
            "annotated",
        )

    # Single-value back-compat: only the matching stage comes back
    response = await authenticated_client.get(
        "/sequences/?processing_stage=seq_annotation_done"
    )
    assert response.status_code == 200
    returned_ids = {item["id"] for item in response.json()["items"]}
    assert sequence_ids["9101"] in returned_ids
    assert sequence_ids["9102"] not in returned_ids

    # no_annotation combined with a real stage: both the annotated sequence
    # and annotation-less sequences are returned, staged-but-unmatched excluded
    bare_seq_data = {
        "source_api": "pyronear_french",
        "alert_api_id": "9104",
        "camera_name": "Multi Stage Camera 4",
        "camera_id": "914",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }
    response = await authenticated_client.post("/sequences/", data=bare_seq_data)
    assert response.status_code == 201
    bare_sequence_id = response.json()["id"]

    response = await authenticated_client.get(
        "/sequences/?processing_stage=no_annotation&processing_stage=annotated"
    )
    assert response.status_code == 200
    returned_ids = {item["id"] for item in response.json()["items"]}
    assert sequence_ids["9102"] in returned_ids
    assert bare_sequence_id in returned_ids
    assert sequence_ids["9101"] not in returned_ids


@pytest.mark.asyncio
async def test_list_sequences_filter_by_annotation_fields(
    authenticated_client: AsyncClient,
):
    """Test filtering sequences by annotation fields like has_smoke, has_false_positives"""
    # Test filtering by has_smoke
    response = await authenticated_client.get("/sequences/?has_smoke=true")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data

    # Test filtering by has_false_positives
    response = await authenticated_client.get("/sequences/?has_false_positives=false")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data

    # Test filtering by has_missed_smoke
    response = await authenticated_client.get("/sequences/?has_missed_smoke=false")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data


@pytest.mark.asyncio
async def test_list_sequences_combined_filters(authenticated_client: AsyncClient):
    """Test combining annotation inclusion with filtering"""
    response = await authenticated_client.get(
        "/sequences/?include_annotation=true&processing_stage=annotated&has_smoke=true"
    )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, dict)
    assert "items" in data

    # Verify that sequences with annotations have the expected fields
    for item in data["items"]:
        assert "annotation" in item
        if item["annotation"]:
            assert item["annotation"]["processing_stage"] == "annotated"
            assert item["annotation"]["has_smoke"] is True


@pytest.mark.asyncio
async def test_create_sequence_with_is_wildfire_alertapi_false(
    authenticated_client: AsyncClient,
):
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "103",
        "camera_name": "test_cam_false",
        "camera_id": "103",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "is_wildfire_alertapi": "other",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    sequence = response.json()
    assert "id" in sequence
    assert sequence["source_api"] == payload["source_api"]
    assert sequence["is_wildfire_alertapi"] == "other"
    assert sequence["camera_name"] == payload["camera_name"]


@pytest.mark.asyncio
async def test_create_duplicate_sequence_unique_constraint(
    authenticated_client: AsyncClient,
):
    """Test that creating sequences with duplicate (alert_api_id, source_api) fails due to unique constraint."""
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "999",
        "camera_name": "test_duplicate_cam",
        "camera_id": "999",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    # First sequence should be created successfully
    response1 = await authenticated_client.post("/sequences", data=payload)
    assert response1.status_code == 201
    sequence1 = response1.json()
    assert "id" in sequence1

    # Second sequence with same alert_api_id and source_api should fail
    payload2 = payload.copy()
    payload2["camera_name"] = (
        "different_camera"  # Different camera but same alert_api_id + source_api
    )
    payload2["camera_id"] = "998"

    response2 = await authenticated_client.post("/sequences", data=payload2)
    # Should return 422 (validation error) or 409 (conflict) due to unique constraint violation
    assert response2.status_code in (
        409,
        422,
        500,
    )  # Different frameworks may return different status codes

    # Verify the first sequence still exists and is accessible
    sequence1_id = sequence1["id"]
    get_response = await authenticated_client.get(f"/sequences/{sequence1_id}")
    assert get_response.status_code == 200
    retrieved_sequence = get_response.json()
    assert retrieved_sequence["alert_api_id"] == int(payload["alert_api_id"])
    assert retrieved_sequence["source_api"] == payload["source_api"]


@pytest.mark.asyncio
async def test_create_sequence_different_source_api_same_alert_id(
    authenticated_client: AsyncClient,
):
    """Test that sequences with same alert_api_id but different source_api can be created."""
    base_payload = {
        "alert_api_id": "888",
        "camera_name": "test_different_source",
        "camera_id": "888",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    # Create sequence with pyronear_french source
    payload1 = base_payload.copy()
    payload1["source_api"] = "pyronear_french"

    response1 = await authenticated_client.post("/sequences", data=payload1)
    assert response1.status_code == 201
    sequence1 = response1.json()
    assert sequence1["source_api"] == "pyronear_french"

    # Create sequence with alert_wildfire source (same alert_api_id, different source_api)
    payload2 = base_payload.copy()
    payload2["source_api"] = "alert_wildfire"
    payload2["camera_name"] = "different_source_camera"
    payload2["camera_id"] = "887"

    response2 = await authenticated_client.post("/sequences", data=payload2)
    assert response2.status_code == 201
    sequence2 = response2.json()
    assert sequence2["source_api"] == "alert_wildfire"

    # Both sequences should have the same alert_api_id but different source_api
    assert sequence1["alert_api_id"] == sequence2["alert_api_id"]
    assert sequence1["source_api"] != sequence2["source_api"]


@pytest.mark.asyncio
async def test_list_sequences_has_annotation_filter(
    authenticated_client: AsyncClient, sequence_session
):
    """Test filtering sequences by presence of annotations."""
    # First, create some sequences
    sequences_data = [
        {
            "source_api": "pyronear_french",
            "alert_api_id": str(2000 + i),
            "camera_name": f"test_cam_{i}",
            "camera_id": str(1000 + i),
            "organisation_name": "test_org",
            "organisation_id": "1",
            "lat": "0.0",
            "lon": "0.0",
            "created_at": (now - timedelta(days=1)).isoformat(),
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        }
        for i in range(3)
    ]

    sequence_ids = []
    for seq_data in sequences_data:
        response = await authenticated_client.post("/sequences/", data=seq_data)
        assert response.status_code == 201
        sequence_ids.append(response.json()["id"])

    # Create annotations for the first two sequences only
    for i in range(2):
        annotation_payload = {
            "sequence_id": sequence_ids[i],
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {"is_smoke": True, "false_positive_types": [], "bboxes": []}
                ]
            },
            "processing_stage": "imported",
            "created_at": datetime.now(UTC).isoformat(),
        }
        response = await authenticated_client.post(
            "/annotations/sequences/", json=annotation_payload
        )
        assert response.status_code == 201

    # Test 1: Get sequences WITHOUT annotations (should only get the third sequence)
    response = await authenticated_client.get("/sequences/?has_annotation=false")
    assert response.status_code == 200
    data = response.json()
    sequences_without_annotations = data["items"]

    # Should have at least our third sequence (might have others from other tests)
    assert any(seq["id"] == sequence_ids[2] for seq in sequences_without_annotations)
    # The first two sequences should NOT be in the results
    assert not any(
        seq["id"] == sequence_ids[0] for seq in sequences_without_annotations
    )
    assert not any(
        seq["id"] == sequence_ids[1] for seq in sequences_without_annotations
    )

    # Test 2: Get sequences WITH annotations (should get the first two sequences)
    response = await authenticated_client.get("/sequences/?has_annotation=true")
    assert response.status_code == 200
    data = response.json()
    sequences_with_annotations = data["items"]

    # Should have our first two sequences
    assert any(seq["id"] == sequence_ids[0] for seq in sequences_with_annotations)
    assert any(seq["id"] == sequence_ids[1] for seq in sequences_with_annotations)
    # The third sequence should NOT be in the results
    assert not any(seq["id"] == sequence_ids[2] for seq in sequences_with_annotations)

    # Test 3: Default behavior (no filter) - should get all sequences
    response = await authenticated_client.get("/sequences/")
    assert response.status_code == 200
    data = response.json()
    all_sequences = data["items"]

    # All three sequences should be present
    for seq_id in sequence_ids:
        assert any(seq["id"] == seq_id for seq in all_sequences)


@pytest.mark.asyncio
async def test_list_sequences_filter_by_camera_name(authenticated_client: AsyncClient):
    """Test filtering sequences by camera name."""
    # Create test sequences with different camera names
    test_sequences = [
        {
            "source_api": "pyronear_french",
            "alert_api_id": "7001",
            "camera_name": "Station North Alpha",
            "camera_id": "701",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.5",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "pyronear_french",
            "alert_api_id": "7002",
            "camera_name": "Station South Beta",
            "camera_id": "702",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.0",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "pyronear_french",
            "alert_api_id": "7003",
            "camera_name": "Tower East Gamma",
            "camera_id": "703",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.5",
            "lon": "2.0",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
    ]

    # Create sequences
    sequence_ids = []
    for seq_data in test_sequences:
        response = await authenticated_client.post("/sequences/", data=seq_data)
        assert response.status_code == 201
        sequence_ids.append(response.json()["id"])

    # Test filtering by exact camera name
    response = await authenticated_client.get(
        "/sequences/?camera_name=Station North Alpha"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    assert (
        len(
            [
                seq
                for seq in filtered_sequences
                if seq["camera_name"] == "Station North Alpha"
            ]
        )
        >= 1
    )
    # Verify no sequences with different camera names are returned
    for seq in filtered_sequences:
        if seq["id"] in sequence_ids:
            assert seq["camera_name"] == "Station North Alpha"

    # Test filtering by another camera name
    response = await authenticated_client.get(
        "/sequences/?camera_name=Tower East Gamma"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    assert (
        len(
            [
                seq
                for seq in filtered_sequences
                if seq["camera_name"] == "Tower East Gamma"
            ]
        )
        >= 1
    )
    for seq in filtered_sequences:
        if seq["id"] in sequence_ids:
            assert seq["camera_name"] == "Tower East Gamma"

    # Test with non-existent camera name
    response = await authenticated_client.get(
        "/sequences/?camera_name=NonExistent Camera"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should not return any of our test sequences
    for seq in filtered_sequences:
        assert seq["id"] not in sequence_ids


@pytest.mark.asyncio
async def test_list_sequences_filter_by_organisation_name(
    authenticated_client: AsyncClient,
):
    """Test filtering sequences by organisation name."""
    # Create test sequences with different organization names
    test_sequences = [
        {
            "source_api": "pyronear_french",
            "alert_api_id": "8001",
            "camera_name": "Camera A",
            "camera_id": "801",
            "organisation_name": "Forest Protection Agency",
            "organisation_id": "10",
            "lat": "43.5",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "alert_wildfire",
            "alert_api_id": "8002",
            "camera_name": "Camera B",
            "camera_id": "802",
            "organisation_name": "National Park Service",
            "organisation_id": "11",
            "lat": "44.0",
            "lon": "2.0",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "api_cenia",
            "alert_api_id": "8003",
            "camera_name": "Camera C",
            "camera_id": "803",
            "organisation_name": "Forest Protection Agency",  # Same org as first
            "organisation_id": "10",
            "lat": "-33.4",
            "lon": "-70.6",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
    ]

    # Create sequences
    sequence_ids = []
    for seq_data in test_sequences:
        response = await authenticated_client.post("/sequences/", data=seq_data)
        assert response.status_code == 201
        sequence_ids.append(response.json()["id"])

    # Test filtering by organization name that has 2 sequences
    response = await authenticated_client.get(
        "/sequences/?organisation_name=Forest Protection Agency"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should return at least 2 sequences with this org name
    matching_sequences = [
        seq
        for seq in filtered_sequences
        if seq["organisation_name"] == "Forest Protection Agency"
    ]
    assert len(matching_sequences) >= 2

    # Verify only sequences with correct org name are returned
    for seq in filtered_sequences:
        if seq["id"] in sequence_ids:
            assert seq["organisation_name"] == "Forest Protection Agency"

    # Test filtering by organization name that has 1 sequence
    response = await authenticated_client.get(
        "/sequences/?organisation_name=National Park Service"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    matching_sequences = [
        seq
        for seq in filtered_sequences
        if seq["organisation_name"] == "National Park Service"
    ]
    assert len(matching_sequences) >= 1

    for seq in filtered_sequences:
        if seq["id"] in sequence_ids:
            assert seq["organisation_name"] == "National Park Service"

    # Test with non-existent organization name
    response = await authenticated_client.get(
        "/sequences/?organisation_name=NonExistent Organization"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should not return any of our test sequences
    for seq in filtered_sequences:
        assert seq["id"] not in sequence_ids


@pytest.mark.asyncio
async def test_list_sequences_combined_name_and_id_filters(
    authenticated_client: AsyncClient,
):
    """Test that name filters work alongside existing ID filters."""
    # Create test sequences
    test_sequences = [
        {
            "source_api": "pyronear_french",
            "alert_api_id": "9001",
            "camera_name": "Test Camera Alpha",
            "camera_id": "901",
            "organisation_name": "Test Organization Alpha",
            "organisation_id": "20",
            "lat": "43.5",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "pyronear_french",
            "alert_api_id": "9002",
            "camera_name": "Test Camera Beta",
            "camera_id": "902",
            "organisation_name": "Test Organization Alpha",  # Same org as first
            "organisation_id": "20",
            "lat": "43.0",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
    ]

    # Create sequences
    sequence_ids = []
    for seq_data in test_sequences:
        response = await authenticated_client.post("/sequences/", data=seq_data)
        assert response.status_code == 201
        sequence_ids.append(response.json()["id"])

    # Test combining camera_name with organisation_id
    response = await authenticated_client.get(
        "/sequences/?camera_name=Test Camera Alpha&organisation_id=20"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should match the first sequence only
    matching_sequences = [
        seq for seq in filtered_sequences if seq["id"] == sequence_ids[0]
    ]
    assert len(matching_sequences) == 1
    assert matching_sequences[0]["camera_name"] == "Test Camera Alpha"
    assert matching_sequences[0]["organisation_id"] == 20

    # Test combining organisation_name with camera_id
    response = await authenticated_client.get(
        "/sequences/?organisation_name=Test Organization Alpha&camera_id=902"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should match the second sequence only
    matching_sequences = [
        seq for seq in filtered_sequences if seq["id"] == sequence_ids[1]
    ]
    assert len(matching_sequences) == 1
    assert matching_sequences[0]["organisation_name"] == "Test Organization Alpha"
    assert matching_sequences[0]["camera_id"] == 902

    # Test incompatible filters (should return no results)
    response = await authenticated_client.get(
        "/sequences/?camera_name=Test Camera Alpha&camera_id=902"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should not match any of our test sequences since camera name doesn't match camera ID
    for seq in filtered_sequences:
        assert seq["id"] not in sequence_ids


@pytest.mark.asyncio
async def test_list_sequences_filter_by_false_positive_types(
    authenticated_client: AsyncClient,
):
    """Test filtering sequences by false positive types."""
    # Create test sequences with annotations containing different false positive types
    test_sequences = [
        {
            "source_api": "pyronear_french",
            "alert_api_id": "8001",
            "camera_name": "FP Test Camera 1",
            "camera_id": "801",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.5",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "pyronear_french",
            "alert_api_id": "8002",
            "camera_name": "FP Test Camera 2",
            "camera_id": "802",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.0",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "pyronear_french",
            "alert_api_id": "8003",
            "camera_name": "FP Test Camera 3",
            "camera_id": "803",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.5",
            "lon": "2.0",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
    ]

    # Create sequences and get their IDs
    sequence_ids = []
    for seq_data in test_sequences:
        response = await authenticated_client.post("/sequences/", data=seq_data)
        assert response.status_code == 201
        sequence_ids.append(response.json()["id"])

    # Create detections first (required for bbox validation) and capture their IDs
    detection_ids = []
    for i, seq_id in enumerate(sequence_ids, 1):
        detection_payload = {
            "sequence_id": str(seq_id),
            "alert_api_id": str(i),
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "algo_predictions": json.dumps(
                {
                    "predictions": [
                        {
                            "xyxyn": [0.1, 0.1, 0.2, 0.2],
                            "confidence": 0.85,
                            "class_name": "smoke",
                        }
                    ]
                }
            ),
        }

        # Create a simple test image for the detection
        import io
        from PIL import Image

        img = Image.new("RGB", (100, 100), color="red")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        files = {"file": ("test.jpg", img_bytes, "image/jpeg")}

        response = await authenticated_client.post(
            "/detections/", data=detection_payload, files=files
        )
        assert response.status_code == 201
        detection_ids.append(response.json()["id"])

    # Create sequence annotations with different false positive types using actual detection IDs
    annotations = [
        {
            "sequence_id": sequence_ids[0],
            "has_smoke": False,
            "has_false_positives": True,
            "false_positive_types": ["antenna", "building"],  # Multiple types
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {
                        "is_smoke": False,
                        "false_positive_types": ["antenna", "building"],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[0],
                                "xyxyn": [0.1, 0.1, 0.2, 0.2],
                            }
                        ],
                    }
                ]
            },
            "processing_stage": "ready_to_annotate",
        },
        {
            "sequence_id": sequence_ids[1],
            "has_smoke": False,
            "has_false_positives": True,
            "false_positive_types": ["lens_flare"],  # Single type
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {
                        "is_smoke": False,
                        "false_positive_types": ["lens_flare"],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[1],
                                "xyxyn": [0.2, 0.2, 0.3, 0.3],
                            }
                        ],
                    }
                ]
            },
            "processing_stage": "ready_to_annotate",
        },
        {
            "sequence_id": sequence_ids[2],
            "has_smoke": True,
            "has_false_positives": False,
            "false_positive_types": [],  # No false positives
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {
                        "is_smoke": True,
                        "false_positive_types": [],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[2],
                                "xyxyn": [0.3, 0.3, 0.4, 0.4],
                            }
                        ],
                    }
                ]
            },
            "processing_stage": "ready_to_annotate",
        },
    ]

    # Create annotations
    for annotation_data in annotations:
        response = await authenticated_client.post(
            "/annotations/sequences/", json=annotation_data
        )
        assert response.status_code == 201

    # Test 1: Filter by single false positive type - should match first sequence
    response = await authenticated_client.get(
        "/sequences/?false_positive_types=antenna&include_annotation=true"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should only match first sequence
    matching_ids = [
        seq["id"] for seq in filtered_sequences if seq["id"] in sequence_ids
    ]
    assert sequence_ids[0] in matching_ids
    assert sequence_ids[1] not in matching_ids
    assert sequence_ids[2] not in matching_ids

    # Test 2: Filter by multiple false positive types - should match first two sequences
    response = await authenticated_client.get(
        "/sequences/?false_positive_types=antenna&false_positive_types=lens_flare&include_annotation=true"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should match first two sequences
    matching_ids = [
        seq["id"] for seq in filtered_sequences if seq["id"] in sequence_ids
    ]
    assert sequence_ids[0] in matching_ids
    assert sequence_ids[1] in matching_ids
    assert sequence_ids[2] not in matching_ids

    # Test 3: Filter by non-existent false positive type - should return validation error
    response = await authenticated_client.get(
        "/sequences/?false_positive_types=nonexistent&include_annotation=true"
    )
    assert response.status_code == 422
    error_data = response.json()
    assert "detail" in error_data
    # Verify it's a validation error for the enum
    assert any("Input should be" in str(error) for error in error_data["detail"])


@pytest.mark.asyncio
async def test_list_sequences_false_positive_types_validation(
    authenticated_client: AsyncClient,
):
    """Test that invalid false positive types return proper validation errors."""
    # Test with invalid false positive type - should return 422 validation error
    response = await authenticated_client.get(
        "/sequences/?false_positive_types=invalid_type"
    )
    assert response.status_code == 422

    # Test with mix of valid and invalid types
    response = await authenticated_client.get(
        "/sequences/?false_positive_types=antenna&false_positive_types=invalid_type"
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_list_sequences_filter_by_smoke_types(
    authenticated_client: AsyncClient,
):
    """Test filtering sequences by smoke types."""
    # Create test sequences with annotations containing different smoke types
    test_sequences = [
        {
            "source_api": "pyronear_french",
            "alert_api_id": "8101",
            "camera_name": "Smoke Test Camera 1",
            "camera_id": "801",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.5",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "pyronear_french",
            "alert_api_id": "8102",
            "camera_name": "Smoke Test Camera 2",
            "camera_id": "802",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.0",
            "lon": "1.5",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
        {
            "source_api": "pyronear_french",
            "alert_api_id": "8103",
            "camera_name": "Smoke Test Camera 3",
            "camera_id": "803",
            "organisation_name": "Test Org",
            "organisation_id": "1",
            "lat": "43.5",
            "lon": "2.0",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        },
    ]

    # Create sequences and get their IDs
    sequence_ids = []
    for seq_data in test_sequences:
        response = await authenticated_client.post("/sequences/", data=seq_data)
        assert response.status_code == 201
        sequence_ids.append(response.json()["id"])

    # Create detections first (required for bbox validation) and capture their IDs
    detection_ids = []
    for i, seq_id in enumerate(sequence_ids, 1):
        detection_payload = {
            "sequence_id": str(seq_id),
            "alert_api_id": str(i),
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "algo_predictions": json.dumps(
                {
                    "predictions": [
                        {
                            "xyxyn": [0.1, 0.1, 0.2, 0.2],
                            "confidence": 0.85,
                            "class_name": "smoke",
                        }
                    ]
                }
            ),
        }

        # Create a simple test image for the detection
        import io
        from PIL import Image

        img = Image.new("RGB", (100, 100), color="red")
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        files = {"file": ("test.jpg", img_bytes, "image/jpeg")}

        response = await authenticated_client.post(
            "/detections/", data=detection_payload, files=files
        )
        assert response.status_code == 201
        detection_ids.append(response.json()["id"])

    # Create sequence annotations with different smoke types using actual detection IDs
    # Note: smoke_types will be derived from sequences_bbox data by derive_smoke_types function
    annotations = [
        {
            "sequence_id": sequence_ids[0],
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {
                        "is_smoke": True,
                        "smoke_type": "wildfire",
                        "false_positive_types": [],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[0],
                                "xyxyn": [0.1, 0.1, 0.2, 0.2],
                            }
                        ],
                    },
                    {
                        "is_smoke": True,
                        "smoke_type": "industrial",
                        "false_positive_types": [],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[0],
                                "xyxyn": [0.15, 0.15, 0.25, 0.25],
                            }
                        ],
                    },
                ]
            },
            "processing_stage": "ready_to_annotate",
        },
        {
            "sequence_id": sequence_ids[1],
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {
                        "is_smoke": True,
                        "smoke_type": "other",
                        "false_positive_types": [],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[1],
                                "xyxyn": [0.2, 0.2, 0.3, 0.3],
                            }
                        ],
                    }
                ]
            },
            "processing_stage": "ready_to_annotate",
        },
        {
            "sequence_id": sequence_ids[2],
            "has_missed_smoke": False,
            "annotation": {
                "sequences_bbox": [
                    {
                        "is_smoke": False,
                        "false_positive_types": ["antenna"],
                        "bboxes": [
                            {
                                "detection_id": detection_ids[2],
                                "xyxyn": [0.3, 0.3, 0.4, 0.4],
                            }
                        ],
                    }
                ]
            },
            "processing_stage": "ready_to_annotate",
        },
    ]

    # Create annotations
    for annotation_data in annotations:
        response = await authenticated_client.post(
            "/annotations/sequences/", json=annotation_data
        )
        assert response.status_code == 201

    # Test 1: Filter by single smoke type - should match first sequence
    response = await authenticated_client.get(
        "/sequences/?smoke_types=wildfire&include_annotation=true"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should only match first sequence
    matching_ids = [
        seq["id"] for seq in filtered_sequences if seq["id"] in sequence_ids
    ]
    assert sequence_ids[0] in matching_ids
    assert sequence_ids[1] not in matching_ids
    assert sequence_ids[2] not in matching_ids

    # Test 2: Filter by multiple smoke types - should match first two sequences
    response = await authenticated_client.get(
        "/sequences/?smoke_types=wildfire&smoke_types=other&include_annotation=true"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should match first two sequences
    matching_ids = [
        seq["id"] for seq in filtered_sequences if seq["id"] in sequence_ids
    ]
    assert sequence_ids[0] in matching_ids
    assert sequence_ids[1] in matching_ids
    assert sequence_ids[2] not in matching_ids

    # Test 3: Filter by smoke type that matches multiple sequences - industrial also in first sequence
    response = await authenticated_client.get(
        "/sequences/?smoke_types=industrial&include_annotation=true"
    )
    assert response.status_code == 200
    data = response.json()
    filtered_sequences = data["items"]

    # Should match first sequence (which has both wildfire and industrial)
    matching_ids = [
        seq["id"] for seq in filtered_sequences if seq["id"] in sequence_ids
    ]
    assert sequence_ids[0] in matching_ids
    assert sequence_ids[1] not in matching_ids
    assert sequence_ids[2] not in matching_ids

    # Test 4: Filter by non-existent smoke type - should return validation error
    response = await authenticated_client.get(
        "/sequences/?smoke_types=nonexistent&include_annotation=true"
    )
    assert response.status_code == 422
    error_data = response.json()
    assert "detail" in error_data
    # Verify it's a validation error for the enum
    assert any("Input should be" in str(error) for error in error_data["detail"])


@pytest.mark.asyncio
async def test_list_sequences_smoke_types_validation(
    authenticated_client: AsyncClient,
):
    """Test that invalid smoke types return proper validation errors."""
    # Test with invalid smoke type - should return 422 validation error
    response = await authenticated_client.get("/sequences/?smoke_types=invalid_type")
    assert response.status_code == 422

    # Test with mix of valid and invalid types
    response = await authenticated_client.get(
        "/sequences/?smoke_types=wildfire&smoke_types=invalid_type"
    )
    assert response.status_code == 422


# Contributor Tests for Embedded Annotations


@pytest.mark.asyncio
async def test_list_sequences_with_include_annotation_includes_contributors(
    authenticated_client: AsyncClient, sequence_session
):
    """Test that sequences with include_annotation=true includes contributor information in embedded annotations."""
    # Create a test sequence
    sequence_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9101",
        "camera_name": "Contributor Test Camera",
        "camera_id": "9101",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    sequence_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload
    )
    assert sequence_response.status_code == 201
    sequence_id = sequence_response.json()["id"]

    # Create a sequence annotation
    annotation_payload = {
        "sequence_id": sequence_id,
        "has_missed_smoke": False,
        "annotation": {
            "sequences_bbox": [
                {"is_smoke": True, "false_positive_types": [], "bboxes": []}
            ]
        },
        "processing_stage": "annotated",
        "created_at": datetime.now(UTC).isoformat(),
    }

    annotation_response = await authenticated_client.post(
        "/annotations/sequences/", json=annotation_payload
    )
    assert annotation_response.status_code == 201

    # Get sequences with annotations included
    list_response = await authenticated_client.get(
        "/sequences/?include_annotation=true"
    )
    assert list_response.status_code == 200

    data = list_response.json()
    assert "items" in data
    assert isinstance(data["items"], list)

    # Find our test sequence in the results
    found_sequence = None
    for sequence in data["items"]:
        if sequence["id"] == sequence_id:
            found_sequence = sequence
            break

    assert found_sequence is not None, "Created sequence should be in the list"

    # Verify the sequence has annotation data
    assert "annotation" in found_sequence
    assert found_sequence["annotation"] is not None

    embedded_annotation = found_sequence["annotation"]

    # Verify the embedded annotation includes contributors field
    assert "contributors" in embedded_annotation
    assert isinstance(embedded_annotation["contributors"], list)
    assert (
        len(embedded_annotation["contributors"]) >= 1
    )  # Should have at least one contributor

    # Check contributor data structure
    contributor = embedded_annotation["contributors"][0]
    assert "id" in contributor
    assert "username" in contributor
    assert isinstance(contributor["id"], int)
    assert isinstance(contributor["username"], str)


@pytest.mark.asyncio
async def test_list_sequences_without_annotation_has_empty_annotation_field(
    authenticated_client: AsyncClient, sequence_session
):
    """Test that sequences without annotations have null annotation field when include_annotation=true."""
    # Create a test sequence without annotation
    sequence_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9102",
        "camera_name": "No Annotation Camera",
        "camera_id": "9102",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    sequence_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload
    )
    assert sequence_response.status_code == 201
    sequence_id = sequence_response.json()["id"]

    # Get sequences with annotations included
    list_response = await authenticated_client.get(
        "/sequences/?include_annotation=true"
    )
    assert list_response.status_code == 200

    data = list_response.json()
    assert "items" in data

    # Find our test sequence in the results
    found_sequence = None
    for sequence in data["items"]:
        if sequence["id"] == sequence_id:
            found_sequence = sequence
            break

    assert found_sequence is not None, "Created sequence should be in the list"

    # Verify the sequence has annotation field but it's null
    assert "annotation" in found_sequence
    assert found_sequence["annotation"] is None  # No annotation exists


@pytest.mark.asyncio
async def test_list_sequences_with_annotation_filter_includes_contributors(
    authenticated_client: AsyncClient, sequence_session
):
    """Test that filtered sequences with annotations include contributor information."""
    # Create a test sequence
    sequence_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9103",
        "camera_name": "Filter Contributors Camera",
        "camera_id": "9103",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    sequence_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload
    )
    assert sequence_response.status_code == 201
    sequence_id = sequence_response.json()["id"]

    # Create a sequence annotation with specific characteristics
    annotation_payload = {
        "sequence_id": sequence_id,
        "has_missed_smoke": False,
        "annotation": {
            "sequences_bbox": [
                {"is_smoke": True, "false_positive_types": [], "bboxes": []}
            ]
        },
        "processing_stage": "annotated",
        "created_at": datetime.now(UTC).isoformat(),
    }

    annotation_response = await authenticated_client.post(
        "/annotations/sequences/", json=annotation_payload
    )
    assert annotation_response.status_code == 201

    # Get sequences with specific filter and annotations included
    list_response = await authenticated_client.get(
        "/sequences/?include_annotation=true&processing_stage=annotated&has_smoke=true"
    )
    assert list_response.status_code == 200

    data = list_response.json()
    assert "items" in data

    # Find our test sequence in the results
    found_sequence = None
    for sequence in data["items"]:
        if sequence["id"] == sequence_id:
            found_sequence = sequence
            break

    assert found_sequence is not None, "Created sequence should match the filters"

    # Verify the sequence has annotation data with contributors
    assert "annotation" in found_sequence
    assert found_sequence["annotation"] is not None

    embedded_annotation = found_sequence["annotation"]

    # Verify annotation matches filter criteria
    assert embedded_annotation["processing_stage"] == "annotated"
    assert embedded_annotation["has_smoke"] is True

    # Verify contributor information is included
    assert "contributors" in embedded_annotation
    assert isinstance(embedded_annotation["contributors"], list)
    assert len(embedded_annotation["contributors"]) >= 1  # Should have contributors

    # Check contributor data structure
    contributor = embedded_annotation["contributors"][0]
    assert "id" in contributor
    assert "username" in contributor
    assert isinstance(contributor["id"], int)
    assert isinstance(contributor["username"], str)


# Comprehensive Contribution Logic Tests for Sequences with Include Annotation


@pytest.mark.asyncio
async def test_sequences_include_annotation_no_contributors_for_non_annotated(
    authenticated_client: AsyncClient, sequence_session
):
    """Test that embedded annotations show empty contributors for non-annotated processing stages."""
    # Create a test sequence
    sequence_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9102",
        "camera_name": "Non-Annotated Test Camera",
        "camera_id": "9102",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }
    sequence_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload
    )
    assert sequence_response.status_code == 201
    sequence_id = sequence_response.json()["id"]

    # Create sequence annotation in imported stage (should NOT record contribution)
    annotation_payload = {
        "sequence_id": sequence_id,
        "has_missed_smoke": False,
        "annotation": {
            "sequences_bbox": [
                {"is_smoke": True, "false_positive_types": [], "bboxes": []}
            ]
        },
        "processing_stage": "imported",
        "created_at": datetime.now(UTC).isoformat(),
    }
    annotation_response = await authenticated_client.post(
        "/annotations/sequences/", json=annotation_payload
    )
    assert annotation_response.status_code == 201

    # Get sequences with annotations included
    list_response = await authenticated_client.get(
        "/sequences/?include_annotation=true"
    )
    assert list_response.status_code == 200

    # Find our test sequence in the results
    found_sequence = None
    for sequence in list_response.json()["items"]:
        if sequence["id"] == sequence_id:
            found_sequence = sequence
            break

    assert found_sequence is not None, "Created sequence should be in the list"
    assert "annotation" in found_sequence
    assert found_sequence["annotation"] is not None

    # Verify embedded annotation has empty contributors for non-annotated stage
    embedded_annotation = found_sequence["annotation"]
    assert "contributors" in embedded_annotation
    assert (
        embedded_annotation["contributors"] == []
    )  # No contributors for imported stage


@pytest.mark.asyncio
async def test_sequences_include_annotation_contributors_for_annotated_only(
    authenticated_client: AsyncClient, sequence_session
):
    """Test that embedded annotations show contributors only for annotated processing stage."""
    # Create a test sequence
    sequence_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9103",
        "camera_name": "Annotated Test Camera",
        "camera_id": "9103",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }
    sequence_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload
    )
    assert sequence_response.status_code == 201
    sequence_id = sequence_response.json()["id"]

    # Create sequence annotation directly in annotated stage (should record contribution)
    annotation_payload = {
        "sequence_id": sequence_id,
        "has_missed_smoke": False,
        "annotation": {
            "sequences_bbox": [
                {"is_smoke": True, "false_positive_types": [], "bboxes": []}
            ]
        },
        "processing_stage": "annotated",
        "created_at": datetime.now(UTC).isoformat(),
    }
    annotation_response = await authenticated_client.post(
        "/annotations/sequences/", json=annotation_payload
    )
    assert annotation_response.status_code == 201

    # Get sequences with annotations included
    list_response = await authenticated_client.get(
        "/sequences/?include_annotation=true"
    )
    assert list_response.status_code == 200

    # Find our test sequence in the results
    found_sequence = None
    for sequence in list_response.json()["items"]:
        if sequence["id"] == sequence_id:
            found_sequence = sequence
            break

    assert found_sequence is not None, "Created sequence should be in the list"
    assert "annotation" in found_sequence
    assert found_sequence["annotation"] is not None

    # Verify embedded annotation has contributors for annotated stage
    embedded_annotation = found_sequence["annotation"]
    assert "contributors" in embedded_annotation
    assert (
        len(embedded_annotation["contributors"]) == 1
    )  # Has contributors for annotated stage
    assert embedded_annotation["contributors"][0]["username"] == "admin"


@pytest.mark.asyncio
async def test_sequences_include_annotation_contribution_workflow(
    authenticated_client: AsyncClient, sequence_session
):
    """Test complete workflow: create in imported → update to annotated → verify contributors in embedded annotation."""
    # Create a test sequence
    sequence_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9104",
        "camera_name": "Workflow Test Camera",
        "camera_id": "9104",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }
    sequence_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload
    )
    assert sequence_response.status_code == 201
    sequence_id = sequence_response.json()["id"]

    # Step 1: Create annotation in imported stage
    annotation_payload = {
        "sequence_id": sequence_id,
        "has_missed_smoke": False,
        "annotation": {
            "sequences_bbox": [
                {"is_smoke": True, "false_positive_types": [], "bboxes": []}
            ]
        },
        "processing_stage": "imported",
        "created_at": datetime.now(UTC).isoformat(),
    }
    annotation_response = await authenticated_client.post(
        "/annotations/sequences/", json=annotation_payload
    )
    assert annotation_response.status_code == 201
    annotation_id = annotation_response.json()["id"]

    # Step 2: Verify sequences with include_annotation shows empty contributors
    list_response = await authenticated_client.get(
        "/sequences/?include_annotation=true"
    )
    assert list_response.status_code == 200
    found_sequence = None
    for sequence in list_response.json()["items"]:
        if sequence["id"] == sequence_id:
            found_sequence = sequence
            break

    assert found_sequence is not None
    embedded_annotation = found_sequence["annotation"]
    assert embedded_annotation["contributors"] == []  # No contributors yet

    # Step 3: Update annotation to annotated stage
    update_response = await authenticated_client.patch(
        f"/annotations/sequences/{annotation_id}",
        json={"processing_stage": "annotated"},
    )
    assert update_response.status_code == 200

    # Step 4: Verify sequences with include_annotation now shows contributors
    list_response_after = await authenticated_client.get(
        "/sequences/?include_annotation=true"
    )
    assert list_response_after.status_code == 200
    found_sequence_after = None
    for sequence in list_response_after.json()["items"]:
        if sequence["id"] == sequence_id:
            found_sequence_after = sequence
            break

    assert found_sequence_after is not None
    embedded_annotation_after = found_sequence_after["annotation"]
    assert len(embedded_annotation_after["contributors"]) == 1  # Now has contributors
    assert embedded_annotation_after["contributors"][0]["username"] == "admin"


@pytest.mark.asyncio
async def test_sequences_include_annotation_mixed_contribution_stages(
    authenticated_client: AsyncClient, sequence_session
):
    """Test that sequences list correctly handles mixed annotation processing stages."""
    # Create two test sequences
    sequence_1_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9105",
        "camera_name": "Mixed Test Camera 1",
        "camera_id": "9105",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }
    sequence_2_payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "9106",
        "camera_name": "Mixed Test Camera 2",
        "camera_id": "9106",
        "organisation_name": "Test Org",
        "organisation_id": "1",
        "lat": "43.5",
        "lon": "1.5",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    sequence_1_response = await authenticated_client.post(
        "/sequences/", data=sequence_1_payload
    )
    sequence_2_response = await authenticated_client.post(
        "/sequences/", data=sequence_2_payload
    )
    assert sequence_1_response.status_code == 201
    assert sequence_2_response.status_code == 201
    sequence_1_id = sequence_1_response.json()["id"]
    sequence_2_id = sequence_2_response.json()["id"]

    # Create annotation for sequence 1 in imported stage (no contributors)
    annotation_1_payload = {
        "sequence_id": sequence_1_id,
        "has_missed_smoke": False,
        "annotation": {
            "sequences_bbox": [
                {"is_smoke": True, "false_positive_types": [], "bboxes": []}
            ]
        },
        "processing_stage": "imported",
        "created_at": datetime.now(UTC).isoformat(),
    }
    await authenticated_client.post(
        "/annotations/sequences/", json=annotation_1_payload
    )

    # Create annotation for sequence 2 in annotated stage (has contributors)
    annotation_2_payload = {
        "sequence_id": sequence_2_id,
        "has_missed_smoke": False,
        "annotation": {
            "sequences_bbox": [
                {"is_smoke": True, "false_positive_types": [], "bboxes": []}
            ]
        },
        "processing_stage": "annotated",
        "created_at": datetime.now(UTC).isoformat(),
    }
    await authenticated_client.post(
        "/annotations/sequences/", json=annotation_2_payload
    )

    # Get all sequences with annotations and verify contribution logic
    list_response = await authenticated_client.get(
        "/sequences/?include_annotation=true"
    )
    assert list_response.status_code == 200

    imported_sequence = None
    annotated_sequence = None
    for sequence in list_response.json()["items"]:
        if sequence["id"] == sequence_1_id:
            imported_sequence = sequence
        elif sequence["id"] == sequence_2_id:
            annotated_sequence = sequence

    assert imported_sequence is not None
    assert annotated_sequence is not None

    # Verify contribution logic for embedded annotations
    assert (
        imported_sequence["annotation"]["contributors"] == []
    )  # No contributors for imported stage
    assert (
        len(annotated_sequence["annotation"]["contributors"]) == 1
    )  # Has contributors for annotated stage
    assert annotated_sequence["annotation"]["contributors"][0]["username"] == "admin"


@pytest.mark.asyncio
async def test_list_sequences_filter_by_null_is_wildfire_alertapi(
    authenticated_client: AsyncClient,
):
    """Test filtering sequences by null is_wildfire_alertapi using the special 'null' filter."""
    # Create a sequence with null is_wildfire_alertapi (no value provided)
    payload_null = {
        "source_api": "pyronear_french",
        "alert_api_id": "999",
        "camera_name": "null_test_cam",
        "camera_id": "999",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "recorded_at": now.isoformat(),
        "last_seen_at": now.isoformat(),
        # Note: is_wildfire_alertapi is intentionally omitted, defaults to None
    }

    # Create a sequence with is_wildfire_alertapi set to wildfire_smoke
    payload_wildfire = {
        "source_api": "pyronear_french",
        "alert_api_id": "998",
        "camera_name": "wildfire_test_cam",
        "camera_id": "998",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "is_wildfire_alertapi": "wildfire_smoke",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "recorded_at": now.isoformat(),
        "last_seen_at": now.isoformat(),
    }

    # Create both sequences
    response_null = await authenticated_client.post("/sequences/", data=payload_null)
    assert response_null.status_code == 201
    null_sequence_id = response_null.json()["id"]

    response_wildfire = await authenticated_client.post(
        "/sequences/", data=payload_wildfire
    )
    assert response_wildfire.status_code == 201
    wildfire_sequence_id = response_wildfire.json()["id"]

    # Test filtering for null values using the special "null" filter
    response = await authenticated_client.get("/sequences/?is_wildfire_alertapi=null")
    assert response.status_code == 200

    data = response.json()
    sequence_ids = [seq["id"] for seq in data["items"]]

    # Should include the null sequence but not the wildfire sequence
    assert null_sequence_id in sequence_ids
    assert wildfire_sequence_id not in sequence_ids

    # Verify that the null sequence actually has null is_wildfire_alertapi
    null_sequence = next(
        (seq for seq in data["items"] if seq["id"] == null_sequence_id), None
    )
    assert null_sequence is not None
    assert null_sequence["is_wildfire_alertapi"] is None

    # Test filtering for wildfire_smoke to make sure it excludes null values
    response_wildfire_filter = await authenticated_client.get(
        "/sequences/?is_wildfire_alertapi=wildfire_smoke"
    )
    assert response_wildfire_filter.status_code == 200

    wildfire_data = response_wildfire_filter.json()
    wildfire_sequence_ids = [seq["id"] for seq in wildfire_data["items"]]

    # Should include the wildfire sequence but not the null sequence
    assert wildfire_sequence_id in wildfire_sequence_ids
    assert null_sequence_id not in wildfire_sequence_ids


@pytest.mark.asyncio
async def test_list_sequences_filter_by_is_unsure_alone(
    authenticated_client: AsyncClient,
):
    """Regression test: is_unsure as the only annotation-level filter must
    trigger the SequenceAnnotation join; it previously produced an implicit
    cross join returning wrong/duplicated sequences."""

    def sequence_payload(alert_api_id: str, camera_id: str) -> dict:
        return {
            "source_api": "pyronear_french",
            "alert_api_id": alert_api_id,
            "camera_name": f"unsure_test_cam_{camera_id}",
            "camera_id": camera_id,
            "organisation_name": "test_org",
            "organisation_id": "1",
            "lat": "0.0",
            "lon": "0.0",
            "recorded_at": (now - timedelta(days=1)).isoformat(),
            "last_seen_at": now.isoformat(),
        }

    sure_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload("9301", "9301")
    )
    unsure_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload("9302", "9302")
    )
    unannotated_response = await authenticated_client.post(
        "/sequences/", data=sequence_payload("9303", "9303")
    )
    assert sure_response.status_code == 201
    assert unsure_response.status_code == 201
    assert unannotated_response.status_code == 201
    sure_id = sure_response.json()["id"]
    unsure_id = unsure_response.json()["id"]
    unannotated_id = unannotated_response.json()["id"]

    for sequence_id, is_unsure in ((sure_id, False), (unsure_id, True)):
        annotation_response = await authenticated_client.post(
            "/annotations/sequences/",
            json={
                "sequence_id": sequence_id,
                "has_missed_smoke": False,
                "is_unsure": is_unsure,
                "annotation": {
                    "sequences_bbox": [
                        {"is_smoke": True, "false_positive_types": [], "bboxes": []}
                    ]
                },
                "processing_stage": "annotated",
                "created_at": datetime.now(UTC).isoformat(),
            },
        )
        assert annotation_response.status_code == 201

    # is_unsure=false must return only sequences whose annotation is not unsure
    response = await authenticated_client.get("/sequences/?is_unsure=false")
    assert response.status_code == 200
    sequence_ids = [seq["id"] for seq in response.json()["items"]]
    assert sure_id in sequence_ids
    assert unsure_id not in sequence_ids
    assert unannotated_id not in sequence_ids
    # a cross join would duplicate rows
    assert len(sequence_ids) == len(set(sequence_ids))

    # is_unsure=true must return only the unsure sequence
    response = await authenticated_client.get("/sequences/?is_unsure=true")
    assert response.status_code == 200
    sequence_ids = [seq["id"] for seq in response.json()["items"]]
    assert unsure_id in sequence_ids
    assert sure_id not in sequence_ids
    assert unannotated_id not in sequence_ids


@pytest.mark.asyncio
async def test_create_sequence_with_alert_api_id_above_int32(
    authenticated_client: AsyncClient,
):
    """Synthetic sibling ids (1_000_000_000 + platform_sid * 1000 + object_index)
    overflow int32 once platform sids pass ~1.15M — the column must be BigInteger."""
    payload = {
        "source_api": "pyronear_french",
        # 2_147_484_000 > 2**31 - 1
        "alert_api_id": str(1_000_000_000 + 1_147_484 * 1000),
        "camera_name": "test_cam_bigint",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    assert response.json()["alert_api_id"] == 2_147_484_000


def _platform_form(source_api: str, alert_api_id: int, **extra) -> dict:
    payload = {
        "source_api": source_api,
        "alert_api_id": str(alert_api_id),
        "camera_name": "test_cam",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }
    payload.update({k: str(v) for k, v in extra.items()})
    return payload


@pytest.mark.asyncio
async def test_create_sequence_defaults_platform_alert_id_identity(
    authenticated_client: AsyncClient,
):
    resp = await authenticated_client.post(
        "/sequences/", data=_platform_form("alert_wildfire", 1_500_000_000)
    )
    assert resp.status_code == 201
    assert resp.json()["platform_alert_id"] == 1_500_000_000


@pytest.mark.asyncio
async def test_create_sequence_decodes_synthetic_when_primary_exists(
    authenticated_client: AsyncClient,
):
    resp = await authenticated_client.post(
        "/sequences/", data=_platform_form("pyronear_french", 170_000)
    )
    assert resp.status_code == 201
    assert resp.json()["platform_alert_id"] == 170_000

    sibling_id = 1_000_000_000 + 170_000 * 1000 + 1
    resp = await authenticated_client.post(
        "/sequences/", data=_platform_form("pyronear_french", sibling_id)
    )
    assert resp.status_code == 201
    assert resp.json()["platform_alert_id"] == 170_000


@pytest.mark.asyncio
async def test_create_sequence_crc32_style_id_stays_identity(
    authenticated_client: AsyncClient,
):
    # >= 1e9 under a platform source but no matching primary -> singleton
    resp = await authenticated_client.post(
        "/sequences/", data=_platform_form("pyronear_french", 1_500_000_777)
    )
    assert resp.status_code == 201
    assert resp.json()["platform_alert_id"] == 1_500_000_777


@pytest.mark.asyncio
async def test_create_sequence_explicit_platform_alert_id_wins(
    authenticated_client: AsyncClient,
):
    resp = await authenticated_client.post(
        "/sequences/",
        data=_platform_form(
            "pyronear_french",
            1_000_000_000 + 170_000 * 1000 + 2,
            platform_alert_id=170_000,
        ),
    )
    assert resp.status_code == 201
    assert resp.json()["platform_alert_id"] == 170_000


@pytest.mark.asyncio
async def test_list_sequences_filter_by_platform_alert_id(
    authenticated_client: AsyncClient,
):
    assert (
        await authenticated_client.post(
            "/sequences/", data=_platform_form("pyronear_french", 170_000)
        )
    ).status_code == 201
    assert (
        await authenticated_client.post(
            "/sequences/",
            data=_platform_form("pyronear_french", 1_000_000_000 + 170_000 * 1000 + 1),
        )
    ).status_code == 201
    assert (
        await authenticated_client.post(
            "/sequences/", data=_platform_form("pyronear_french", 99)
        )
    ).status_code == 201

    resp = await authenticated_client.get(
        "/sequences/",
        params={"source_api": "pyronear_french", "platform_alert_id": 170_000},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 2
    assert {item["platform_alert_id"] for item in items} == {170_000}


@pytest.mark.asyncio
async def test_needs_localization_filter(
    authenticated_client: AsyncClient, async_session
):
    now = datetime(2026, 8, 3, 12, 0, tzinfo=UTC)

    async def make(
        alert_api_id, *, has_smoke, has_missed_smoke, is_unsure, smoke_types=None
    ):
        seq = Sequence(
            source_api=SourceApi.PYRONEAR_FRENCH_API,
            alert_api_id=alert_api_id,
            platform_alert_id=alert_api_id,
            created_at=now,
            recorded_at=now,
            last_seen_at=now,
            camera_name="cam",
            camera_id=1,
            lat=0.0,
            lon=0.0,
            organisation_name="org",
            organisation_id=1,
        )
        async_session.add(seq)
        await async_session.flush()
        async_session.add(
            SequenceAnnotation(
                sequence_id=seq.id,
                has_smoke=has_smoke,
                has_false_positives=not has_smoke,
                # only wildfire localizes
                smoke_types=(
                    smoke_types
                    if smoke_types is not None
                    else (["wildfire"] if has_smoke else [])
                ),
                has_missed_smoke=has_missed_smoke,
                is_unsure=is_unsure,
                annotation={"sequences_bbox": []},
                processing_stage=SequenceAnnotationProcessingStage.ANNOTATED,
                created_at=now,
            )
        )
        await async_session.commit()
        return seq

    smoke = await make(9001, has_smoke=True, has_missed_smoke=False, is_unsure=False)
    missed = await make(9002, has_smoke=False, has_missed_smoke=True, is_unsure=False)
    fp = await make(9003, has_smoke=False, has_missed_smoke=False, is_unsure=False)
    unsure = await make(9004, has_smoke=True, has_missed_smoke=False, is_unsure=True)
    industrial = await make(
        9006,
        has_smoke=True,
        has_missed_smoke=False,
        is_unsure=False,
        smoke_types=["industrial"],
    )

    # No-annotation sequence: should be excluded from both filters
    no_ann = Sequence(
        source_api=SourceApi.PYRONEAR_FRENCH_API,
        alert_api_id=9005,
        platform_alert_id=9005,
        created_at=now,
        recorded_at=now,
        last_seen_at=now,
        camera_name="cam",
        camera_id=1,
        lat=0.0,
        lon=0.0,
        organisation_name="org",
        organisation_id=1,
    )
    async_session.add(no_ann)
    await async_session.commit()

    resp = await authenticated_client.get(
        "/sequences", params={"needs_localization": True}
    )
    assert resp.status_code == 200
    ids = {item["id"] for item in resp.json()["items"]}
    assert ids == {smoke.id, missed.id}

    resp = await authenticated_client.get(
        "/sequences", params={"needs_localization": False}
    )
    ids = {item["id"] for item in resp.json()["items"]}
    assert ids == {fp.id, unsure.id, industrial.id}


@pytest.mark.asyncio
async def test_create_sequence_with_temporal_model_score(
    authenticated_client: AsyncClient,
):
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "300",
        "camera_name": "test_cam_temporal",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
        "temporal_model_score": "0.87",
        "temporal_model_version": "0.1.0",
        "temporal_api_version": "v1.4.2",
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    sequence = response.json()
    assert sequence["temporal_model_score"] == 0.87
    assert sequence["temporal_model_version"] == "0.1.0"
    assert sequence["temporal_api_version"] == "v1.4.2"

    fetched = await authenticated_client.get(f"/sequences/{sequence['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["temporal_model_score"] == 0.87


@pytest.mark.asyncio
async def test_create_sequence_without_temporal_fields_stores_null(
    authenticated_client: AsyncClient,
):
    """Absent fields must store None, not 0.0 — NULL means 'never scored'."""
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "301",
        "camera_name": "test_cam_no_temporal",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    sequence = response.json()
    assert sequence["temporal_model_score"] is None
    assert sequence["temporal_model_version"] is None
    assert sequence["temporal_api_version"] is None


@pytest.mark.asyncio
async def test_create_sequence_accepts_zero_score(authenticated_client: AsyncClient):
    """0.0 is a real verdict and must round-trip as 0.0, never as None."""
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "302",
        "camera_name": "test_cam_zero_temporal",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
        "temporal_model_score": "0.0",
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    assert response.json()["temporal_model_score"] == 0.0


async def _create_scored_sequence(client: AsyncClient, alert_api_id: str, score=None):
    """Create a sequence and return its JSON, optionally pre-scored."""
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": alert_api_id,
        "camera_name": "cam_refresh",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }
    if score is not None:
        payload["temporal_model_score"] = score
        payload["temporal_model_version"] = "0.1.0"
        payload["temporal_api_version"] = "0.2.0"
    response = await client.post("/sequences/", data=payload)
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_patch_temporal_score_updates_all_three_columns(
    authenticated_client: AsyncClient,
):
    created = await _create_scored_sequence(authenticated_client, "400")
    assert created["temporal_model_score"] is None

    response = await authenticated_client.patch(
        "/sequences/temporal-score",
        json={
            "source_api": "pyronear_french",
            "alert_api_id": 400,
            "temporal_model_score": 0.6905358697477871,
            "temporal_model_version": "0.2.0",
            "temporal_api_version": "0.3.1",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["id"]
    assert body["temporal_model_score"] == 0.6905358697477871
    assert body["temporal_model_version"] == "0.2.0"
    assert body["temporal_api_version"] == "0.3.1"

    fetched = await authenticated_client.get(f"/sequences/{created['id']}")
    assert fetched.json()["temporal_model_score"] == 0.6905358697477871


@pytest.mark.asyncio
async def test_patch_temporal_score_explicit_null_resets(
    authenticated_client: AsyncClient,
):
    """The sibling-reset case: a previously scored row must be clearable."""
    created = await _create_scored_sequence(authenticated_client, "401", score="0.87")
    assert created["temporal_model_score"] == 0.87

    response = await authenticated_client.patch(
        "/sequences/temporal-score",
        json={
            "source_api": "pyronear_french",
            "alert_api_id": 401,
            "temporal_model_score": None,
            "temporal_model_version": None,
            "temporal_api_version": None,
        },
    )
    assert response.status_code == 200
    assert response.json()["temporal_model_score"] is None

    fetched = await authenticated_client.get(f"/sequences/{created['id']}")
    assert fetched.json()["temporal_model_score"] is None


@pytest.mark.asyncio
async def test_patch_temporal_score_unknown_sequence_returns_404(
    authenticated_client: AsyncClient,
):
    response = await authenticated_client.patch(
        "/sequences/temporal-score",
        json={
            "source_api": "pyronear_french",
            "alert_api_id": 999999999,
            "temporal_model_score": 0.5,
            "temporal_model_version": None,
            "temporal_api_version": None,
        },
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_patch_temporal_score_requires_all_three_fields(
    authenticated_client: AsyncClient,
):
    """Absent must not be silently treated as null — that is how a stale
    sibling score would survive a refresh."""
    await _create_scored_sequence(authenticated_client, "402")

    response = await authenticated_client.patch(
        "/sequences/temporal-score",
        json={
            "source_api": "pyronear_french",
            "alert_api_id": 402,
            "temporal_model_score": 0.5,
        },
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patch_temporal_score_is_scoped_to_source_api(
    authenticated_client: AsyncClient,
):
    """alert_api_id alone is not unique — the natural key is the pair."""
    await _create_scored_sequence(authenticated_client, "403")

    response = await authenticated_client.patch(
        "/sequences/temporal-score",
        json={
            "source_api": "api_cenia",
            "alert_api_id": 403,
            "temporal_model_score": 0.5,
            "temporal_model_version": None,
            "temporal_api_version": None,
        },
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_sequence_read_exposes_is_manual_defaulting_false(
    authenticated_client: AsyncClient,
):
    """An imported sequence is never manual, and the flag must reach clients.

    SequenceRead enumerates its fields rather than deriving them from the
    model, so a new column is invisible without explicit plumbing — and both
    the delete guard and the localize UI key off this one.
    """
    payload = {
        "source_api": "pyronear_french",
        "alert_api_id": "99100",
        "camera_name": "test_cam",
        "camera_id": "1",
        "organisation_name": "test_org",
        "organisation_id": "1",
        "is_wildfire_alertapi": "wildfire_smoke",
        "azimuth": "90",
        "lat": "0.0",
        "lon": "0.0",
        "created_at": (now - timedelta(days=1)).isoformat(),
        "recorded_at": (now - timedelta(days=1)).isoformat(),
        "last_seen_at": now.isoformat(),
    }

    response = await authenticated_client.post("/sequences/", data=payload)
    assert response.status_code == 201
    assert response.json()["is_manual"] is False


@pytest.mark.asyncio
async def test_patch_platform_detections_count(authenticated_client: AsyncClient):
    created = await _create_scored_sequence(authenticated_client, "410")
    assert created["platform_detections_count"] is None

    key = {"source_api": "pyronear_french", "alert_api_id": 410}
    response = await authenticated_client.patch(
        "/sequences/platform-detections-count",
        json={**key, "platform_detections_count": 47},
    )
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]
    assert response.json()["platform_detections_count"] == 47

    # None means "this run does not know": the stored count survives.
    response = await authenticated_client.patch(
        "/sequences/platform-detections-count",
        json={**key, "platform_detections_count": None},
    )
    assert response.status_code == 200
    assert response.json()["platform_detections_count"] == 47
