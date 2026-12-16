"""Platform crops and detections count through the import scripts."""

import scripts.data_transfer.ingestion.alert_api.shared as shared
from app.clients.annotation_api import AnnotationAPIError
from scripts.data_transfer.ingestion.alert_api import client, sequence_fetching

from factories import make_record

BOX = [0.1, 0.1, 0.2, 0.2, 0.9]
OTHER = [0.5, 0.5, 0.6, 0.6, 0.8]


def _crop(box, name):
    return {
        "box": box[:4],
        "bucket_key": f"crop/{name}.jpg",
        "url": f"https://c/{name}",
    }


def _stored(box):
    return {
        "predictions": [{"xyxyn": box[:4], "confidence": 0.9, "class_name": "smoke"}]
    }


def test_fetch_keeps_one_crop_per_box_across_the_image_dedupe(monkeypatch):
    """Two rows share one image; the dedupe keeps one row but both crops."""
    rows = [
        {
            "id": 1,
            "bucket_key": "img.jpg",
            "created_at": "2026-07-01T10:00:00",
            "bbox": "[(0.1,0.1,0.2,0.2,0.9)]",
            "crop_bucket_key": "crop/a.jpg",
            "crop_url": "https://c/a",
        },
        {
            "id": 2,
            "bucket_key": "img.jpg",
            "created_at": "2026-07-01T10:00:00",
            "bbox": "[(0.5,0.5,0.6,0.6,0.8)]",
            "crop_bucket_key": "crop/b.jpg",
            "crop_url": "https://c/b",
        },
    ]
    monkeypatch.setattr(client, "list_sequence_detections", lambda **kwargs: rows)
    sequence = {
        "id": 5,
        "camera_id": 7,
        "started_at": "2026-07-01T10:00:00",
        "last_seen_at": "2026-07-01T10:30:00",
        "detections_count": 47,
    }

    records = sequence_fetching.process_single_sequence_detections(
        sequence, {}, {}, "https://api", "token", 20, "asc"
    )

    assert len(records) == 1
    assert records[0]["sequence_detections_count"] == 47
    assert records[0]["detection_crops"] == [_crop(BOX, "a"), _crop(OTHER, "b")]


def test_record_crop_matches_the_lane_box_only():
    crops = [_crop(BOX, "a"), _crop(OTHER, "b")]
    assert shared._record_crop(
        make_record(1, "2026-07-01T10:00:00", [OTHER], detection_crops=crops)
    ) == _crop(OTHER, "b")
    # A merged lane box has no crop of its own.
    merged = [0.1, 0.1, 0.6, 0.6, 0.9]
    assert (
        shared._record_crop(
            make_record(1, "2026-07-01T10:00:00", [merged], detection_crops=crops)
        )
        is None
    )
    assert shared._record_crop(make_record(1, "2026-07-01T10:00:00", [BOX])) is None


def test_new_detection_gets_its_crop_and_a_crop_failure_keeps_it(monkeypatch):
    calls = []
    monkeypatch.setattr(
        shared,
        "create_sequence",
        lambda url, token, data: calls.append(("seq", data)) or {"id": 99},
    )
    monkeypatch.setattr(
        shared,
        "create_detection_from_bucket_key",
        lambda url, token, data, source_key: {"id": 500, "crop_bucket_key": None},
    )

    def failing_crop(url, token, detection_id, source_key=None, source_url=None):
        calls.append(("crop", detection_id, source_key, source_url))
        raise AnnotationAPIError("boom")

    monkeypatch.setattr(shared, "set_detection_crop", failing_crop)
    record = make_record(
        1,
        "2026-07-01T10:00:00",
        [BOX],
        detection_crops=[_crop(BOX, "a")],
        sequence_detections_count=47,
    )

    result = shared.post_sequence_to_annotation_api("http://api", [record], "token")

    assert result["successful_detections"] == 1
    assert calls[0][1]["platform_detections_count"] == 47
    assert calls[1] == ("crop", 500, "crop/a.jpg", None)


def test_reimport_backfills_count_and_missing_crops_only(monkeypatch):
    def conflict(url, token, data):
        exc = AnnotationAPIError("exists")
        exc.status_code = 409
        raise exc

    monkeypatch.setattr(shared, "create_sequence", conflict)
    monkeypatch.setattr(shared, "update_sequence_temporal_score", lambda *a: {"id": 99})
    counts = []
    monkeypatch.setattr(
        shared,
        "update_sequence_platform_detections_count",
        lambda url, token, data: counts.append(data) or {"id": 99},
    )
    monkeypatch.setattr(
        shared,
        "list_detections",
        lambda url, token, **params: {
            "items": [
                {
                    "id": 500,
                    "alert_api_id": 1,
                    "crop_bucket_key": None,
                    "algo_predictions": _stored(BOX),
                },
                {
                    "id": 501,
                    "alert_api_id": 2,
                    "crop_bucket_key": "already.jpg",
                    "algo_predictions": _stored(BOX),
                },
                # Stored with another object's box: the split changed between runs.
                {
                    "id": 502,
                    "alert_api_id": 3,
                    "crop_bucket_key": None,
                    "algo_predictions": _stored(OTHER),
                },
            ],
            "pages": 1,
        },
    )
    cropped = []
    monkeypatch.setattr(
        shared,
        "set_detection_crop",
        lambda url, token, detection_id, source_key=None, source_url=None: (
            cropped.append((detection_id, source_key, source_url))
        ),
    )
    records = [
        make_record(
            det_id,
            f"2026-07-01T10:0{det_id}:00",
            [BOX],
            detection_crops=[_crop(BOX, f"c{det_id}")],
            sequence_detections_count=47,
        )
        for det_id in (1, 2, 3)
    ]

    result = shared.post_sequence_to_annotation_api(
        "http://api", records, "token", force_url=True
    )

    assert result["skipped"] is True
    assert counts[0]["platform_detections_count"] == 47
    # force_url sends the URL. Left alone: the detection that already has a
    # crop, and the one whose stored box is not the crop's box.
    assert cropped == [(500, None, "https://c/c1")]
